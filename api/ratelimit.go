package main

import (
	"sync"
	"time"

	"github.com/gin-gonic/gin"
)

// In-process sliding-window rate limiter (single-node deployment; mirrors the
// legacy Python design). Keyed by bucket + identifier (user id or IP).
type rateLimiter struct {
	mu     sync.Mutex
	events map[string][]time.Time
}

func newRateLimiter() *rateLimiter { return &rateLimiter{events: map[string][]time.Time{}} }

var errRateLimited = &apiError{429, "rate_limited", "Too many requests. Try again later."}

func (rl *rateLimiter) allow(key string, max int, window time.Duration) bool {
	rl.mu.Lock()
	defer rl.mu.Unlock()
	now := time.Now()
	q := rl.events[key]
	kept := q[:0]
	for _, t := range q {
		if now.Sub(t) < window {
			kept = append(kept, t)
		}
	}
	if len(kept) >= max {
		rl.events[key] = kept
		return false
	}
	rl.events[key] = append(kept, now)
	return true
}

func clientIP(c *gin.Context) string { return c.ClientIP() }
