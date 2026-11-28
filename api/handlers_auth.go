package main

import (
	"net/http"
	"strings"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/jackc/pgx/v5/pgxpool"
)

func GuestAuth(pool *pgxpool.Pool, limiter *rateLimiter, cfg Config) gin.HandlerFunc {
	return func(c *gin.Context) {
		if !limiter.allow("guest:"+clientIP(c), cfg.rateGuestCreate[0], time.Hour) {
			failErr(c, errRateLimited)
			return
		}
		userID, err := createGuest(pool)
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		token, expires, err := issueToken(pool, userID, cfg.GuestTTLHours)
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		logEvent(c, "guest_created", "user_id", userID)
		c.JSON(http.StatusCreated, gin.H{
			"access_token": token, "token_type": "bearer",
			"expires_at": expires, "is_guest": true,
		})
	}
}

func Register(pool *pgxpool.Pool, limiter *rateLimiter, cfg Config) gin.HandlerFunc {
	return func(c *gin.Context) {
		if !limiter.allow("register:"+clientIP(c), 5, time.Hour) {
			failErr(c, errRateLimited)
			return
		}
		var body struct {
			Email    string `json:"email" binding:"required"`
			Password string `json:"password" binding:"required"`
		}
		if err := c.ShouldBindJSON(&body); err != nil {
			fail(c, 422, "invalid_request", "Email and password are required.")
			return
		}
		email := strings.ToLower(strings.TrimSpace(body.Email))
		if !strings.Contains(email, "@") || len(email) < 5 || len(email) > 254 {
			fail(c, 422, "invalid_email", "Enter a valid email address.")
			return
		}
		if len(body.Password) < 10 || len(body.Password) > 200 {
			fail(c, 422, "weak_password", "Password must be at least 10 characters.")
			return
		}
		hash, err := hashPassword(body.Password)
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		var userID string
		err = pool.QueryRow(c,
			`INSERT INTO users (email, password_hash, plan, is_guest) VALUES ($1,$2,'free',FALSE)
			 RETURNING id`, email, hash).Scan(&userID)
		if err != nil {
			if strings.Contains(err.Error(), "duplicate key") {
				fail(c, 409, "email_taken", "An account with this email already exists.")
				return
			}
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		token, expires, err := issueToken(pool, userID, cfg.SessionTTLHours)
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		logEvent(c, "user_registered", "user_id", userID)
		c.JSON(http.StatusCreated, gin.H{
			"access_token": token, "token_type": "bearer",
			"expires_at": expires, "is_guest": false,
		})
	}
}

func Login(pool *pgxpool.Pool, limiter *rateLimiter, cfg Config) gin.HandlerFunc {
	return func(c *gin.Context) {
		if !limiter.allow("login:"+clientIP(c), 10, 5*time.Minute) {
			failErr(c, errRateLimited)
			return
		}
		var body struct {
			Email    string `json:"email" binding:"required"`
			Password string `json:"password" binding:"required"`
		}
		if err := c.ShouldBindJSON(&body); err != nil {
			fail(c, 422, "invalid_request", "Email and password are required.")
			return
		}
		email := strings.ToLower(strings.TrimSpace(body.Email))
		var userID, hash string
		err := pool.QueryRow(c,
			`SELECT id, password_hash FROM users WHERE email=$1 AND is_guest=FALSE`,
			email).Scan(&userID, &hash)
		if err != nil || !verifyPassword(body.Password, hash) {
			fail(c, 401, "invalid_credentials", "Incorrect email or password.")
			return
		}
		token, expires, err := issueToken(pool, userID, cfg.SessionTTLHours)
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		logEvent(c, "user_login", "user_id", userID)
		c.JSON(http.StatusOK, gin.H{
			"access_token": token, "token_type": "bearer",
			"expires_at": expires, "is_guest": false,
		})
	}
}

func Me(pool *pgxpool.Pool) gin.HandlerFunc {
	return func(c *gin.Context) {
		c.JSON(http.StatusOK, currentUser(c))
	}
}

func ChangePassword(pool *pgxpool.Pool, limiter *rateLimiter) gin.HandlerFunc {
	return func(c *gin.Context) {
		user := currentUser(c)
		if user.IsGuest {
			failErr(c, errForbidden)
			return
		}
		if !limiter.allow("password:"+user.ID, 5, time.Hour) {
			failErr(c, errRateLimited)
			return
		}
		var body struct {
			Current string `json:"current_password" binding:"required"`
			Next    string `json:"new_password" binding:"required"`
		}
		if err := c.ShouldBindJSON(&body); err != nil {
			fail(c, 422, "invalid_request", "Current and new password are required.")
			return
		}
		var hash string
		if err := pool.QueryRow(c, `SELECT password_hash FROM users WHERE id=$1`,
			user.ID).Scan(&hash); err != nil || !verifyPassword(body.Current, hash) {
			fail(c, 401, "invalid_credentials", "Current password is incorrect.")
			return
		}
		if len(body.Next) < 10 || len(body.Next) > 200 {
			fail(c, 422, "weak_password", "Password must be at least 10 characters.")
			return
		}
		newHash, err := hashPassword(body.Next)
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		if _, err := pool.Exec(c, `UPDATE users SET password_hash=$1 WHERE id=$2`, newHash, user.ID); err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		// Invalidate every session, including the current one.
		if _, err := pool.Exec(c, `DELETE FROM sessions WHERE user_id=$1`, user.ID); err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		logEvent(c, "password_changed", "user_id", user.ID)
		c.JSON(http.StatusOK, gin.H{"ok": true})
	}
}

func DeleteAccount(pool *pgxpool.Pool, limiter *rateLimiter, store *Storage) gin.HandlerFunc {
	return func(c *gin.Context) {
		user := currentUser(c)
		if user.IsGuest {
			failErr(c, errForbidden)
			return
		}
		if !limiter.allow("account_delete:"+user.ID, 3, time.Hour) {
			failErr(c, errRateLimited)
			return
		}
		var body struct {
			Password string `json:"password" binding:"required"`
		}
		if err := c.ShouldBindJSON(&body); err != nil {
			fail(c, 422, "invalid_request", "Password confirmation is required.")
			return
		}
		var hash string
		if err := pool.QueryRow(c, `SELECT password_hash FROM users WHERE id=$1 AND is_guest=FALSE`,
			user.ID).Scan(&hash); err != nil || !verifyPassword(body.Password, hash) {
			fail(c, 401, "invalid_credentials", "Password is incorrect.")
			return
		}
		// Collect every object key owned by the user before the cascade.
		rows, err := pool.Query(c, `SELECT object_key FROM images WHERE user_id=$1`, user.ID)
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		var keys []string
		for rows.Next() {
			var k string
			if rows.Scan(&k) == nil {
				keys = append(keys, k)
			}
		}
		rows.Close()
		if _, err := pool.Exec(c, `DELETE FROM users WHERE id=$1`, user.ID); err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		for _, k := range keys {
			_ = store.Delete(c, k)
		}
		logEvent(c, "account_deleted", "user_id", user.ID)
		c.JSON(http.StatusOK, gin.H{"ok": true})
	}
}
