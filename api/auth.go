package main

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/base64"
	"errors"
	"fmt"
	"strings"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
	"golang.org/x/crypto/scrypt"
)

const scryptN = 1 << 14
const scryptR, scryptP = 8, 1

type SessionUser struct {
	ID      string `json:"id"`
	Email   string `json:"email"`
	Plan    string `json:"plan"`
	IsGuest bool   `json:"is_guest"`
}

func hashPassword(password string) (string, error) {
	salt := make([]byte, 16)
	if _, err := rand.Read(salt); err != nil {
		return "", err
	}
	dk, err := scrypt.Key([]byte(password), salt, scryptN, scryptR, scryptP, 32)
	if err != nil {
		return "", err
	}
	return "scrypt$16384$8$1$" + base64.StdEncoding.EncodeToString(salt) + "$" + base64.StdEncoding.EncodeToString(dk), nil
}

func verifyPassword(password, stored string) bool {
	parts := strings.Split(stored, "$")
	if len(parts) != 6 || parts[0] != "scrypt" {
		return false
	}
	var n, r, p int
	if _, err := fmt.Sscanf(parts[1]+" "+parts[2]+" "+parts[3], "%d %d %d", &n, &r, &p); err != nil {
		return false
	}
	salt, err1 := base64.StdEncoding.DecodeString(parts[4])
	want, err2 := base64.StdEncoding.DecodeString(parts[5])
	if err1 != nil || err2 != nil {
		return false
	}
	dk, err := scrypt.Key([]byte(password), salt, n, r, p, len(want))
	if err != nil {
		return false
	}
	return subtle.ConstantTimeCompare(dk, want) == 1
}

func issueToken(pool *pgxpool.Pool, userID string, ttlHours int) (string, time.Time, error) {
	raw := make([]byte, 32)
	if _, err := rand.Read(raw); err != nil {
		return "", time.Time{}, err
	}
	token := base64.RawURLEncoding.EncodeToString(raw)
	hash := sha256hex(token)
	expires := time.Now().Add(time.Duration(ttlHours) * time.Hour)
	if _, err := pool.Exec(context.Background(),
		`INSERT INTO sessions (token_hash, user_id, expires_at) VALUES ($1,$2,$3)`,
		hash, userID, expires); err != nil {
		return "", time.Time{}, err
	}
	return token, expires, nil
}

func sha256hex(s string) string {
	sum := sha256.Sum256([]byte(s))
	return base64.RawURLEncoding.EncodeToString(sum[:])
}

func cryptoRandRead(b []byte) (int, error) {
	return rand.Read(b)
}

func sha256HexBytes(data []byte) string {
	sum := sha256.Sum256(data)
	return base64.RawURLEncoding.EncodeToString(sum[:])
}

func sessionUser(pool *pgxpool.Pool, token string) (*SessionUser, error) {
	if token == "" {
		return nil, nil
	}
	var u SessionUser
	err := pool.QueryRow(context.Background(),
		`SELECT u.id, coalesce(u.email,'guest'), u.plan, u.is_guest
		 FROM sessions s JOIN users u ON u.id = s.user_id
		 WHERE s.token_hash=$1 AND s.expires_at > now()`, sha256hex(token)).Scan(&u.ID, &u.Email, &u.Plan, &u.IsGuest)
	if errors.Is(err, pgx.ErrNoRows) {
		return nil, nil
	}
	return &u, err
}

// AuthMiddleware resolves the Bearer token into a SessionUser (or 401).
func AuthMiddleware(pool *pgxpool.Pool) gin.HandlerFunc {
	return func(c *gin.Context) {
		u, err := sessionUser(pool, bearerToken(c))
		if err != nil || u == nil {
			abortErr(c, errUnauthenticated)
			return
		}
		c.Set("user", u)
		c.Next()
	}
}

func bearerToken(c *gin.Context) string {
	h := c.GetHeader("Authorization")
	if strings.HasPrefix(h, "Bearer ") {
		return strings.TrimPrefix(h, "Bearer ")
	}
	return ""
}

func currentUser(c *gin.Context) *SessionUser {
	v, ok := c.Get("user")
	if !ok {
		return nil
	}
	return v.(*SessionUser)
}

// Guest identity is created server-side: the client only holds the token.
func createGuest(pool *pgxpool.Pool) (string, error) {
	var id string
	err := pool.QueryRow(context.Background(),
		`INSERT INTO users (plan, is_guest) VALUES ('guest', TRUE) RETURNING id`).Scan(&id)
	return id, err
}
