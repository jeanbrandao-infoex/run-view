package main

import (
	"log"
	"os"
	"os/signal"
	"strconv"
	"syscall"

	"context"
	"infoex.local/run/internal/jobs"
	"infoex.local/run/internal/runner"
	"infoex.local/run/internal/worker"
)

func main() {
	root := os.Getenv("INFOEX_RUN_DATA")
	if root == "" {
		root = "./data"
	}
	store, err := jobs.NewStore(root)
	if err != nil {
		log.Fatal("cannot open store")
	}
	executor := &runner.Docker{Root: store.Root, Image: os.Getenv("INFOEX_RUN_IMAGE")}
	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()
	slots := 1
	if value := os.Getenv("INFOEX_RUN_WORKERS"); value != "" {
		parsed, err := strconv.Atoi(value)
		if err != nil || parsed < 1 || parsed > worker.MaxSlots {
			log.Fatal("INFOEX_RUN_WORKERS must be 1..4")
		}
		slots = parsed
	}
	service := &worker.Worker{Store: store, Runner: executor, Slots: slots}
	if err = service.Loop(ctx); err != nil {
		log.Fatal(err)
	}
}
