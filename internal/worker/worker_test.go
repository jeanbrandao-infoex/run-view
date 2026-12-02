package worker

import (
	"context"
	"errors"
	"strings"
	"sync"
	"testing"
	"time"

	"infoex.local/run/internal/jobs"
	"infoex.local/run/internal/runner"
)

type fakeRunner struct{ Fail bool }

func (fake fakeRunner) Run(ctx context.Context, job jobs.Job) (runner.Result, error) {
	if fake.Fail {
		return runner.Result{}, errors.New("provider secret should not leak")
	}
	return runner.Result{Summary: "3 accounts processed", Outputs: []jobs.Output{{Name: "result.csv", Size: 10}}}, nil
}

// slowRunner records how many jobs run at the same time.
type slowRunner struct {
	mu     sync.Mutex
	active int
	peak   int
}

func (slow *slowRunner) Run(ctx context.Context, job jobs.Job) (runner.Result, error) {
	slow.mu.Lock()
	slow.active++
	if slow.active > slow.peak {
		slow.peak = slow.active
	}
	slow.mu.Unlock()
	select {
	case <-ctx.Done():
	case <-time.After(300 * time.Millisecond):
	}
	slow.mu.Lock()
	slow.active--
	slow.mu.Unlock()
	return runner.Result{Summary: "ok"}, nil
}

func TestSlotsRunJobsAtTheSameTime(t *testing.T) {
	for _, slots := range []int{1, 2} {
		store, _ := jobs.NewStore(t.TempDir())
		first, _, _ := store.Create("tenant-a", "key-a", jobs.Request{Code: "print(1)", TimeoutSeconds: 30})
		second, _, _ := store.Create("tenant-b", "key-b", jobs.Request{Code: "print(2)", TimeoutSeconds: 30})
		slow := &slowRunner{}
		service := &Worker{Store: store, Runner: slow, Slots: slots}
		ctx, cancel := context.WithCancel(context.Background())
		done := make(chan error, 1)
		go func() { done <- service.run(ctx, 10*time.Millisecond) }()
		deadline := time.Now().Add(5 * time.Second)
		for time.Now().Before(deadline) {
			a, _ := store.Get(first.ID, "tenant-a")
			b, _ := store.Get(second.ID, "tenant-b")
			if a.State == "completed" && b.State == "completed" {
				break
			}
			time.Sleep(20 * time.Millisecond)
		}
		cancel()
		if err := <-done; err != nil {
			t.Fatalf("slots %d: %v", slots, err)
		}
		a, _ := store.Get(first.ID, "tenant-a")
		b, _ := store.Get(second.ID, "tenant-b")
		if a.State != "completed" || b.State != "completed" {
			t.Fatalf("slots %d: both jobs should finish: %s %s", slots, a.State, b.State)
		}
		if slow.peak != slots {
			t.Fatalf("slots %d: %d jobs ran at the same time", slots, slow.peak)
		}
	}
}

func TestWorkerPersistsTerminalResult(t *testing.T) {
	store, _ := jobs.NewStore(t.TempDir())
	job, _, _ := store.Create("tenant", "key", jobs.Request{Code: "print(1)"})
	service := &Worker{Store: store, Runner: fakeRunner{}, Image: "sha256:" + strings.Repeat("a", 64)}
	if err := service.Once(context.Background()); err != nil {
		t.Fatal(err)
	}
	got, _ := store.Get(job.ID, "tenant")
	if got.State != "completed" || len(got.Outputs) != 1 || got.Image != service.Image {
		t.Fatal(got)
	}
	job, _, _ = store.Create("tenant", "key2", jobs.Request{Code: "print(1)"})
	service.Runner = fakeRunner{Fail: true}
	if err := service.Once(context.Background()); err != nil {
		t.Fatal(err)
	}
	got, _ = store.Get(job.ID, "tenant")
	if got.State != "failed" || strings.Contains(got.Error, "secret") {
		t.Fatal(got)
	}
}

type scriptFailure struct{}

func (scriptFailure) Run(ctx context.Context, job jobs.Job) (runner.Result, error) {
	return runner.Result{Summary: "Traceback: KeyError: 'Valor'"}, runner.ErrAnalysisFailed
}

// A failed script keeps its bounded output (the traceback) for the routine builder; other failures do not.
func TestWorkerKeepsTheTracebackOfAFailedScript(t *testing.T) {
	store, _ := jobs.NewStore(t.TempDir())
	job, _, _ := store.Create("tenant", "key", jobs.Request{Code: "print(1)"})
	service := &Worker{Store: store, Runner: scriptFailure{}}
	if err := service.Once(context.Background()); err != nil {
		t.Fatal(err)
	}
	got, _ := store.Get(job.ID, "tenant")
	if got.State != "failed" || got.Error != "analysis_failed" || !strings.Contains(got.Summary, "KeyError") || len(got.Outputs) != 0 {
		t.Fatal(got)
	}
}
