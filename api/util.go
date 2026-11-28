package main

import (
	"encoding/json"
	"time"
	"fmt"
	"strconv"
	"strings"

	"github.com/gin-gonic/gin"
	"github.com/jackc/pgx/v5/pgxpool"
)

// ConfigRoute returns the authenticated configuration payload (limits + profiles + retention).
func ConfigRoute(cfg Config) gin.HandlerFunc {
	return func(c *gin.Context) {
		c.JSON(200, gin.H{
			"profiles": gin.H{
				"balanced": gin.H{"iters": 250, "max_delta_8bit": 8, "method": "encoder_attack"},
				"strong":   gin.H{"iters": 1000, "max_delta_8bit": 8, "method": "encoder_attack"},
				"research": gin.H{"iters": 2000, "max_delta_8bit": 13, "method": "encoder_attack"},
			},
			"limits": gin.H{
				"max_upload_mb": cfg.MaxUploadMB, "max_pixels": cfg.MaxPixels,
				"max_batch_files": cfg.MaxBatchFiles, "formats": []string{"JPEG", "PNG", "WebP"},
			},
			"retention_days": cfg.RetentionDays,
		})
	}
}

func ImageDetail(pool *pgxpool.Pool) gin.HandlerFunc {
	return func(c *gin.Context) {
		user := currentUser(c)
		row := pool.QueryRow(c, `
			SELECT i.id, i.display_name, i.width, i.height, i.format, i.size_bytes, i.created_at,
			       COALESCE(o.id,''), COALESCE(o.width,0), COALESCE(o.height,0)
			FROM images i
			LEFT JOIN jobs j ON j.image_id = i.id AND j.status='completed'
			LEFT JOIN images o ON o.id = j.output_image_id
			WHERE i.id=$1 AND i.user_id=$2
			ORDER BY j.finished_at DESC NULLS LAST LIMIT 1`, c.Param("image_id"), user.ID)
		var id, displayName, format string
		var width, height int
		var sizeBytes int64
		var createdAt time.Time
		var outID string
		var outW, outH int
		if err := row.Scan(&id, &displayName, &width, &height, &format, &sizeBytes, &createdAt,
			&outID, &outW, &outH); err != nil {
			failErr(c, errNotFound)
			return
		}
		protected := gin.H{}
		if outID != "" {
			protected = gin.H{"id": outID, "width": outW, "height": outH}
		}
		c.JSON(200, gin.H{
			"id": id, "display_name": displayName, "width": width, "height": height,
			"format": format, "size_bytes": sizeBytes, "created_at": createdAt,
			"protected": protected,
		})
	}
}

func itoa(n int) string { return strconv.Itoa(n) }

func itoarg(n int) string { return strconv.Itoa(n) }

func clampInt(raw string, min, max, def int) int {
	n, err := strconv.Atoi(raw)
	if err != nil {
		return def
	}
	if n < min {
		return min
	}
	if n > max {
		return max
	}
	return n
}

func truncate(s string, n int) string {
	if len(s) <= n {
		return s
	}
	return s[:n]
}

func seedFor(seed *int64) int64 {
	if seed != nil {
		return *seed
	}
	return time.Now().UnixNano() & 0x7FFFFFFF
}

func rawJSON(b []byte) json.RawMessage { return json.RawMessage(b) }

var _ = fmt.Sprintf
var _ = strings.TrimSpace

func randRead(b []byte) (int, error) {
	return cryptoRandRead(b)
}

func genUUID() string { return newUUID() }

func newUUID() string {
	b := make([]byte, 16)
	if _, err := randRead(b); err != nil {
		panic(err)
	}
	b[6] = (b[6] & 0x0f) | 0x40
	b[8] = (b[8] & 0x3f) | 0x80
	return fmt.Sprintf("%x-%x-%x-%x-%x", b[0:4], b[4:6], b[6:8], b[8:10], b[10:16])
}

func sha256hexBytes(data []byte) string { return sha256HexBytes(data) }
