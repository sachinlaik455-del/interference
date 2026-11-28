package main

// Plan entitlements — the single lookup point for every plan limit (mirrors
// interference/server/plans.py in the legacy stack). Future billing flips
// users.plan; no other code changes.

type PlanLimits struct {
	Name           string
	IsGuest        bool
	MaxBatchFiles  int
	StorageMB      int
	ActiveJobs     int
	UploadsPerDay  int  // 0 = no daily cap (account plans use monthly)
	MonthlyJobs    int  // 0 = no monthly cap
	RetentionHours int  // guests: auto-purge window
	RetentionDays  int  // accounts: retention window
}

func limitsFor(cfg Config, plan string) PlanLimits {
	if plan == "guest" {
		return PlanLimits{
			Name: "guest", IsGuest: true,
			MaxBatchFiles:  cfg.GuestMaxFiles,
			StorageMB:      cfg.GuestStorageMB,
			ActiveJobs:     cfg.GuestActiveJobs,
			UploadsPerDay:  cfg.GuestUploadsDay,
			MonthlyJobs:    0,
			RetentionHours: cfg.GuestRetentionH,
		}
	}
	if plan == "pro" {
		// Placeholder for the future paid tier — same as free until billing exists.
		return freeLimits(cfg)
	}
	return freeLimits(cfg) // "free" and any unknown plan
}

func freeLimits(cfg Config) PlanLimits {
	return PlanLimits{
		Name: "free", IsGuest: false,
		MaxBatchFiles:  cfg.MaxBatchFiles,
		StorageMB:      cfg.FreeStorageMB,
		ActiveJobs:     cfg.MaxActiveJobs,
		UploadsPerDay:  0,
		MonthlyJobs:    cfg.FreeMonthlyJobs,
		RetentionHours: 0,
		RetentionDays:  cfg.RetentionDays,
	}
}
