package main

import (
	"bytes"
	"context"
	"io"
	"net/http"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"

	"github.com/minio/minio-go/v7"
)

type ImageRecord struct {
	ID          string    `json:"id"`
	DisplayName string    `json:"display_name"`
	Width       int       `json:"width"`
	Height      int       `json:"height"`
	Format      string    `json:"format"`
	SizeBytes   int64     `json:"size_bytes"`
	CreatedAt   time.Time `json:"created_at"`
}

const contentTypeImages = "image/jpeg, image/png, image/webp"

func scanImageRow(row pgx.Row) (*ImageRecord, error) {
	var r ImageRecord
	err := row.Scan(&r.ID, &r.DisplayName, &r.Width, &r.Height, &r.Format, &r.SizeBytes, &r.CreatedAt)
	return &r, err
}

func ownImage(ctx context.Context, pool *pgxpool.Pool, imageID, userID string) (objectKey, kind string, ok bool) {
	err := pool.QueryRow(ctx,
		`SELECT object_key, kind FROM images WHERE id=$1 AND user_id=$2`, imageID, userID).Scan(&objectKey, &kind)
	return objectKey, kind, err == nil
}

func sanitizeName(name string) string {
	out := []rune{}
	for _, r := range name {
		if (r >= 'a' && r <= 'z') || (r >= 'A' && r <= 'Z') || (r >= '0' && r <= '9') ||
			r == '.' || r == '_' || r == '-' || r == '(' || r == ')' || r == ' ' {
			out = append(out, r)
		}
	}
	if len(out) == 0 {
		return "image"
	}
	if len(out) > 120 {
		return string(out[:120])
	}
	return string(out)
}

// UploadImages handles multipart upload with signature validation and per-plan quotas.
func UploadImages(pool *pgxpool.Pool, store *Storage, limiter *rateLimiter, cfg Config) gin.HandlerFunc {
	return func(c *gin.Context) {
		user := currentUser(c)
		limits := limitsFor(cfg, user.Plan)

		if !limiter.allow("upload:"+user.ID, 24, 5*time.Minute) {
			failErr(c, errRateLimited)
			return
		}
		form, err := c.MultipartForm()
		if err != nil || len(form.File["files"]) == 0 {
			fail(c, 422, "invalid_request", "Multipart files required.")
			return
		}
		files := form.File["files"]
		if len(files) > limits.MaxBatchFiles {
			fail(c, 422, "batch_limit", "Upload between 1 and "+itoa(limits.MaxBatchFiles)+" files.")
			return
		}
		maxBytes := int64(cfg.MaxUploadMB) * 1024 * 1024

		created := []gin.H{}
		for _, fh := range files {
			if fh.Size > maxBytes {
				fail(c, 413, "file_too_large", "Each file must be at most "+itoa(cfg.MaxUploadMB)+" MB.")
				return
			}
			fhReader, err := fh.Open()
			if err != nil {
				fail(c, 422, "invalid_request", "Could not read file.")
				return
			}
			data, err := io.ReadAll(fhReader)
			fhReader.Close()
			if err != nil {
				fail(c, 422, "invalid_request", "Could not read file.")
				return
			}
			meta, apiErr := InspectImage(data, cfg.MaxPixels)
			if apiErr != nil {
				failErr(c, apiErr)
				return
			}

			// Quota + insert + S3 put in one atomic-ish flow; quota check first.
			var used int64
			if err := pool.QueryRow(c, `SELECT COALESCE(SUM(size_bytes),0) FROM images WHERE user_id=$1`,
				user.ID).Scan(&used); err != nil {
				fail(c, 500, "internal_error", "Internal server error.")
				return
			}
			if used+fh.Size > int64(limits.StorageMB)*1024*1024 {
				fail(c, 413, "storage_quota", "Storage quota exceeded. Delete some images first.")
				return
			}
			if limits.UploadsPerDay > 0 {
				var recent int
				if err := pool.QueryRow(c,
					`SELECT COUNT(*) FROM images WHERE user_id=$1 AND created_at > now() - interval '24 hours'`,
					user.ID).Scan(&recent); err != nil {
					fail(c, 500, "internal_error", "Internal server error.")
					return
				}
				if recent+len(files) > limits.UploadsPerDay {
					fail(c, 429, "guest_daily_limit",
						"Guest limit: "+itoa(limits.UploadsPerDay)+" images per day. Create a free account for a larger allowance.")
					return
				}
			}

			objectKey := user.ID + "/" + genUUID()
			if err := store.Put(c, objectKey, data); err != nil {
				fail(c, 500, "internal_error", "Internal server error.")
				return
			}
			var imageID string
			err = pool.QueryRow(c,
				`INSERT INTO images (user_id, kind, display_name, object_key, sha256, size_bytes,
				 width, height, format) VALUES ($1,'original',$2,$3,$4,$5,$6,$7,$8) RETURNING id`,
				user.ID, sanitizeName(fh.Filename), objectKey, sha256hexBytes(data), fh.Size,
				meta.Width, meta.Height, meta.Format).Scan(&imageID)
			if err != nil {
				_ = store.Delete(c, objectKey)
				fail(c, 500, "internal_error", "Internal server error.")
				return
			}
			logEvent(c, "image_uploaded", "image_id", imageID)
			created = append(created, gin.H{
				"id": imageID, "display_name": sanitizeName(fh.Filename),
				"width": meta.Width, "height": meta.Height,
				"format": meta.Format, "size_bytes": fh.Size,
			})
		}
		c.JSON(http.StatusCreated, gin.H{"images": created})
	}
}

func ListImages(pool *pgxpool.Pool) gin.HandlerFunc {
	return func(c *gin.Context) {
		user := currentUser(c)
		q := c.Query("q")
		limit := clampInt(c.Query("limit"), 1, 100, 20)
		offset := clampInt(c.Query("offset"), 0, 1_000_000, 0)
		where := "i.user_id=$1 AND i.kind='original'"
		args := []any{user.ID}
		if q != "" {
			where += " AND i.display_name LIKE $2"
			args = append(args, "%"+truncate(q, 100)+"%")
		}
		query := `SELECT i.id, i.display_name, i.width, i.height, i.format, i.size_bytes, i.created_at,
			COALESCE(j.status,''), COUNT(*) OVER()
			FROM images i
			LEFT JOIN jobs j ON j.id = (SELECT id FROM jobs WHERE image_id = i.id ORDER BY created_at DESC LIMIT 1)
			WHERE ` + where + ` ORDER BY i.created_at DESC LIMIT ` + itoarg(limit) + ` OFFSET ` + itoarg(offset)
		rows, err := pool.Query(c, query, args...)
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		defer rows.Close()
		images := []gin.H{}
		total := 0
		for rows.Next() {
			var r ImageRecord
			var status string
			if err := rows.Scan(&r.ID, &r.DisplayName, &r.Width, &r.Height, &r.Format, &r.SizeBytes,
				&r.CreatedAt, &status, &total); err != nil {
				fail(c, 500, "internal_error", "Internal server error.")
				return
			}
			images = append(images, gin.H{
				"id": r.ID, "display_name": r.DisplayName, "width": r.Width, "height": r.Height,
				"format": r.Format, "size_bytes": r.SizeBytes, "created_at": r.CreatedAt,
				"job_status": status,
			})
		}
		c.JSON(http.StatusOK, gin.H{"total": total, "images": images})
	}
}

func ImageContent(pool *pgxpool.Pool, store *Storage) gin.HandlerFunc {
	return func(c *gin.Context) {
		user := currentUser(c)
		objectKey, kind, ok := ownImage(c, pool, c.Param("image_id"), user.ID)
		if !ok {
			failErr(c, errNotFound)
			return
		}
		obj, err := store.Open(c, objectKey)
		if err != nil {
			fail(c, 404, "file_missing", "Stored file is missing.")
			return
		}
		defer obj.Close()
		data, err := io.ReadAll(obj)
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		ctype := "application/octet-stream"
		switch sniffFormat(data) {
		case "JPEG":
			ctype = "image/jpeg"
		case "PNG":
			ctype = "image/png"
		case "WEBP":
			ctype = "image/webp"
		}
		name := kind + ".bin"
		c.DataFromReader(http.StatusOK, int64(len(data)), ctype, bytes.NewReader(data), map[string]string{
			"Content-Disposition": `attachment; filename="` + name + `"`,
		})
	}
}

func DeleteImage(pool *pgxpool.Pool, store *Storage) gin.HandlerFunc {
	return func(c *gin.Context) {
		user := currentUser(c)
		imageID := c.Param("image_id")
		_, _, ok := ownImage(c, pool, imageID, user.ID)
		if !ok {
			failErr(c, errNotFound)
			return
		}
		// Collect output object keys (jobs.output_image_id is SET NULL on delete,
		// so outputs must be removed explicitly, matching the legacy behavior).
		rows, err := pool.Query(c,
			`SELECT object_key FROM images WHERE id=$1 OR id IN
			 (SELECT output_image_id FROM jobs WHERE image_id=$1 AND output_image_id IS NOT NULL)`,
			imageID)
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		var keys []string
		for rows.Next() {
			var k string
			if err := rows.Scan(&k); err == nil {
				keys = append(keys, k)
			}
		}
		rows.Close()
		if _, err := pool.Exec(c, `DELETE FROM images WHERE id=$1 OR id IN
			 (SELECT output_image_id FROM jobs WHERE image_id=$1 AND output_image_id IS NOT NULL)`,
			imageID); err != nil {
			fail(c, 500, "internal_error", "Internal server_error.")
			return
		}
		if _, err := pool.Exec(c, `DELETE FROM jobs WHERE image_id=$1`, imageID); err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		for _, k := range keys {
			_ = store.Delete(c, k)
		}
		logEvent(c, "image_deleted", "image_id", imageID)
		c.JSON(http.StatusOK, gin.H{"ok": true})
	}
}

var _ = minio.PutObjectOptions{}

// DownloadURL issues a short-lived presigned GET URL for one owned image
// (original or protected). Canvas/img loads cannot carry Bearer headers, so
// clients fetch this URL and render from it directly.
func DownloadURL(pool *pgxpool.Pool, store *Storage) gin.HandlerFunc {
	return func(c *gin.Context) {
		user := currentUser(c)
		objectKey, _, ok := ownImage(c, pool, c.Param("image_id"), user.ID)
		if !ok {
			failErr(c, errNotFound)
			return
		}
		urlStr, err := store.PresignGET(c, objectKey, 10*time.Minute)
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		c.JSON(http.StatusOK, gin.H{"url": urlStr, "expires_in": 600})
	}
}
