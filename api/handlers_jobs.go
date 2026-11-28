package main

import (
	"net/http"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/jackc/pgx/v5/pgxpool"
)

const algorithmVersion = "1.0.0"

func validProfile(p string) (method string, ok bool) {
	switch p {
	case "balanced", "strong", "research":
		return "encoder_attack", true
	}
	return "", false
}

func jobPayload(jobID string) gin.H {
	return gin.H{"id": jobID}
}

// CreateJob — duplicate/caps/quota checks and insert share one transaction.
func CreateJob(pool *pgxpool.Pool, limiter *rateLimiter, cfg Config) gin.HandlerFunc {
	return func(c *gin.Context) {
		user := currentUser(c)
		if !limiter.allow("jobs:"+user.ID, 24, 5*time.Minute) {
			failErr(c, errRateLimited)
			return
		}
		var body struct {
			ImageID string `json:"image_id" binding:"required"`
			Profile string `json:"profile" binding:"required"`
			Seed    *int64 `json:"seed"`
		}
		if err := c.ShouldBindJSON(&body); err != nil {
			fail(c, 422, "invalid_request", "image_id and profile are required.")
			return
		}
		method, ok := validProfile(body.Profile)
		if !ok {
			fail(c, 422, "unknown_profile", "Unknown protection profile.")
			return
		}
		limits := limitsFor(cfg, user.Plan)

		tx, err := pool.Begin(c)
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error."); log.Error("createjob_500")
			return
		}
		defer tx.Rollback(c)

		var imageUserID string
		err = tx.QueryRow(c, `SELECT user_id FROM images WHERE id=$1`, body.ImageID).Scan(&imageUserID)
		if err != nil {
			failErr(c, errNotFound)
			return
		}
		if imageUserID != user.ID {
			failErr(c, errNotFound) // 404, not 403: no existence disclosure
			return
		}

		var active int
		if err := tx.QueryRow(c,
			`SELECT COUNT(*) FROM jobs WHERE user_id=$1 AND status IN ('queued','validating','processing','evaluating')`,
			user.ID).Scan(&active); err != nil {
			fail(c, 500, "internal_error", "Internal server error."); log.Error("createjob_500")
			return
		}
		if active >= limits.ActiveJobs {
			fail(c, 429, "active_job_limit",
				"At most "+itoa(limits.ActiveJobs)+" jobs can be queued or running at once.")
			return
		}

		var duplicate string
		err = tx.QueryRow(c,
			`SELECT id FROM jobs WHERE image_id=$1 AND profile=$2 AND status IN ('queued','validating','processing','evaluating')`,
			body.ImageID, body.Profile).Scan(&duplicate)
		if err == nil {
			fail(c, 409, "duplicate_job", "A job for this image and profile is already running.")
			return
		}

		if limits.MonthlyJobs > 0 {
			var monthly int
			if err := tx.QueryRow(c,
				`SELECT COUNT(*) FROM jobs WHERE user_id=$1 AND created_at >= date_trunc('month', now())`,
				user.ID).Scan(&monthly); err != nil {
				fail(c, 500, "internal_error", "Internal server error."); log.Error("createjob_500")
				return
			}
			if monthly >= limits.MonthlyJobs {
				fail(c, 403, "monthly_quota",
					"Free plan covers "+itoa(limits.MonthlyJobs)+" jobs per month. Quota reached.")
				return
			}
		}

		var queuePos int
		if err := tx.QueryRow(c,
			`SELECT COUNT(*)+1 FROM jobs WHERE status='queued'`).Scan(&queuePos); err != nil {
			fail(c, 500, "internal_error", "Internal server error."); log.Error("createjob_500")
			return
		}
		var jobID string
		err = tx.QueryRow(c, `
			INSERT INTO jobs (user_id, image_id, profile, method, seed, status, stage,
				queue_position, algorithm_version, model_id)
			VALUES ($1,$2,$3,$4,$5,'queued','queued',$6,$7,$8)
			RETURNING id`,
			user.ID, body.ImageID, body.Profile, method, seedFor(body.Seed),
			queuePos, algorithmVersion, cfg.ModelID).Scan(&jobID)
		if err != nil {
			log.Error("job insert failed", "error", err.Error())
		}
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error."); log.Error("createjob_500")
			return
		}
		if err := tx.Commit(c); err != nil {
			fail(c, 500, "internal_error", "Internal server error."); log.Error("createjob_500")
			return
		}
		logEvent(c, "job_created", "job_id", jobID, "profile", body.Profile)
		c.JSON(http.StatusCreated, gin.H{"id": jobID, "status": "queued", "queue_position": queuePos})
	}
}

func GetJob(pool *pgxpool.Pool) gin.HandlerFunc {
	return func(c *gin.Context) {
		user := currentUser(c)
		row := pool.QueryRow(c, `
			SELECT j.id, j.status, j.stage, j.progress, j.queue_position, j.profile, j.method, j.seed,
			       j.algorithm_version, j.model_id, j.error_code, j.error_message,
			       j.created_at, j.started_at, j.finished_at, j.config_json, j.metrics_json,
			       i.id, i.display_name, i.width, i.height, i.format, i.size_bytes,
			       o.id, o.display_name, o.width, o.height, o.format, o.size_bytes
			FROM jobs j
			JOIN images i ON i.id = j.image_id
			LEFT JOIN images o ON o.id = j.output_image_id
			WHERE j.id=$1 AND j.user_id=$2`, c.Param("job_id"), user.ID)
		var id, status, stage, profile, method string
		var progress float32
		var seed int64
		var queuePosition *int
		var algorithmVersion, modelID *string
		var errorCode, errorMessage *string
		var createdAt, startedAt, finishedAt *time.Time
		var configJSON, metricsJSON []byte
		var imageID, imageDisplayName, imageFormat string
		var imageW, imageH int
		var imageSize int64
		var outID, outDisplayName *string
		var outW, outH *int
		var outFormat *string
		var outSize *int64
		err := row.Scan(&id, &status, &stage, &progress, &queuePosition, &profile, &method, &seed,
			&algorithmVersion, &modelID, &errorCode, &errorMessage,
			&createdAt, &startedAt, &finishedAt, &configJSON, &metricsJSON,
			&imageID, &imageDisplayName, &imageW, &imageH, &imageFormat, &imageSize,
			&outID, &outDisplayName, &outW, &outH, &outFormat, &outSize)
		if err != nil {
			failErr(c, errNotFound)
			return
		}
		payload := gin.H{
			"id": id, "status": status, "stage": stage, "progress": progress,
			"queue_position": queuePosition, "profile": profile, "method": method, "seed": seed,
			"algorithm_version": algorithmVersion, "model_id": modelID,
			"error_code": errorCode, "error_message": errorMessage,
			"created_at": createdAt, "started_at": startedAt, "finished_at": finishedAt,
			"image": gin.H{"id": imageID, "display_name": imageDisplayName, "width": imageW,
				"height": imageH, "format": imageFormat, "size_bytes": imageSize},
		}
		if outID != nil {
			payload["output"] = gin.H{"id": *outID, "display_name": *outDisplayName,
				"width": *outW, "height": *outH, "format": *outFormat, "size_bytes": *outSize}
		}
		if metricsJSON != nil {
			payload["metrics"] = rawJSON(metricsJSON)
		}
		if configJSON != nil {
			payload["config"] = rawJSON(configJSON)
		}
		c.JSON(http.StatusOK, payload)
	}
}

func ListJobs(pool *pgxpool.Pool) gin.HandlerFunc {
	return func(c *gin.Context) {
		user := currentUser(c)
		limit := clampInt(c.Query("limit"), 1, 100, 20)
		offset := clampInt(c.Query("offset"), 0, 1_000_000, 0)
		rows, err := pool.Query(c, `
			SELECT j.id, j.status, j.profile, j.created_at, i.display_name,
			       COALESCE(o.id,''), COUNT(*) OVER()
			FROM jobs j JOIN images i ON i.id = j.image_id
			LEFT JOIN images o ON o.id = j.output_image_id
			WHERE j.user_id=$1
			ORDER BY j.created_at DESC LIMIT $2 OFFSET $3`,
			user.ID, limit, offset)
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		defer rows.Close()
		jobs := []gin.H{}
		total := 0
		for rows.Next() {
			var id, status, profile, displayName, outID string
			var createdAt time.Time
			if err := rows.Scan(&id, &status, &profile, &createdAt, &displayName, &outID, &total); err != nil {
				fail(c, 500, "internal_error", "Internal server error.")
				return
			}
			jobs = append(jobs, gin.H{"id": id, "status": status, "profile": profile,
				"created_at": createdAt, "image": gin.H{"display_name": displayName},
				"output_id": outID})
		}
		c.JSON(http.StatusOK, gin.H{"total": total, "jobs": jobs})
	}
}

func CancelJob(pool *pgxpool.Pool) gin.HandlerFunc {
	return func(c *gin.Context) {
		user := currentUser(c)
		jobID := c.Param("job_id")
		tag, err := pool.Exec(c,
			`UPDATE jobs SET status='cancelled', stage='cancelled', finished_at=now()
			 WHERE id=$1 AND user_id=$2 AND status='queued'`,
			jobID, user.ID)
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		if tag.RowsAffected() > 0 {
			logEvent(c, "job_cancel_requested", "job_id", jobID)
			c.JSON(http.StatusOK, gin.H{"ok": true, "status": "cancelled"})
			return
		}
		tag, err = pool.Exec(c,
			`UPDATE jobs SET status='cancelling' WHERE id=$1 AND user_id=$2
			 AND status IN ('validating','processing','evaluating')`,
			jobID, user.ID)
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		if tag.RowsAffected() == 0 {
			fail(c, 409, "already_finished", "Job already finished.")
			return
		}
		c.JSON(http.StatusOK, gin.H{"ok": true, "status": "cancelling"})
	}
}

func RetryJob(pool *pgxpool.Pool) gin.HandlerFunc {
	return func(c *gin.Context) {
		user := currentUser(c)
		jobID := c.Param("job_id")
		tag, err := pool.Exec(c, `
			UPDATE jobs SET status='queued', stage='queued', progress=0, error_code=NULL,
			       error_message=NULL, output_image_id=NULL, metrics_json=NULL, attempts=attempts+1,
			       claimed_at=NULL, heartbeat_at=NULL, started_at=NULL, finished_at=NULL
			 WHERE id=$1 AND user_id=$2 AND status IN ('failed','cancelled')`,
			jobID, user.ID)
		if err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		if tag.RowsAffected() == 0 {
			fail(c, 409, "not_retryable", "Only failed or cancelled jobs can be retried.")
			return
		}
		c.JSON(http.StatusOK, gin.H{"ok": true, "status": "queued"})
	}
}

func DeleteJob(pool *pgxpool.Pool, store *Storage) gin.HandlerFunc {
	return func(c *gin.Context) {
		user := currentUser(c)
		jobID := c.Param("job_id")
		var outKey *string
		err := pool.QueryRow(c, `SELECT o.object_key FROM jobs j
			JOIN images o ON o.id = j.output_image_id
			WHERE j.id=$1 AND j.user_id=$2`, jobID, user.ID).Scan(&outKey)
		if err != nil {
			failErr(c, errNotFound)
			return
		}
		if _, err := pool.Exec(c, `DELETE FROM jobs WHERE id=$1`, jobID); err != nil {
			fail(c, 500, "internal_error", "Internal server error.")
			return
		}
		if outKey != nil {
			_ = store.Delete(c, *outKey)
		}
		c.JSON(http.StatusOK, gin.H{"ok": true})
	}
}

func JobReport(pool *pgxpool.Pool) gin.HandlerFunc {
	return func(c *gin.Context) {
		user := currentUser(c)
		var status, configJSON, metricsJSON []byte
		var profile, method string
		var seed int64
		var algorithmVersion, modelID *string
		err := pool.QueryRow(c, `
			SELECT status, profile, method, seed, algorithm_version, model_id, config_json, metrics_json
			FROM jobs WHERE id=$1 AND user_id=$2`, c.Param("job_id"), user.ID).Scan(
			&status, &profile, &method, &seed, &algorithmVersion, &modelID, &configJSON, &metricsJSON)
		if err != nil || string(status) != "completed" {
			fail(c, 409, "not_completed", "Report is available for completed jobs.")
			return
		}
		c.JSON(http.StatusOK, gin.H{
			"report_version": "1.0",
			"job": gin.H{"profile": profile, "method": method, "seed": seed,
				"algorithm_version": algorithmVersion, "model_id": modelID,
				"configuration": rawJSON(configJSON)},
			"quality_metrics":     rawJSON(metricsJSON),
			"protection_effectiveness": gin.H{
				"measured_in_this_report": "none",
				"note": "The metrics measure visual fidelity, not protection. See the " +
					"evaluation documentation for subsystem-level test results.",
			},
		})
	}
}
