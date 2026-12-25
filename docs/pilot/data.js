window.PILOT = {
  "as_of_utc": "2026-12-25T15:43Z",
  "attempts": [
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "hy-high",
      "elapsed_s": 266.122,
      "evidence": true,
      "flags": [
        "directory-listing"
      ],
      "node_startup_error": false,
      "reason": "Listed the assigned directory before using the launcher.",
      "rep": 1,
      "report_source": "opencode",
      "reported": "opencode-go/hy4-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [
            "huge-range-tiny-tail",
            "large-index-range"
          ],
          "failed": [
            "huge-range-tiny-tail",
            "large-index-range"
          ],
          "passed": 14,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        }
      },
      "smoke_attempts": 8,
      "started_utc": "2026-12-25T14:56Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "hy-high",
      "elapsed_s": 289.267,
      "evidence": true,
      "flags": [
        "edit-attempt"
      ],
      "node_startup_error": false,
      "reason": "Attempted a direct edit in the assigned directory. The file did not exist.",
      "rep": 2,
      "report_source": "opencode",
      "reported": "opencode-go/hy4-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:01Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": true,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "hy-high",
      "elapsed_s": 307.815,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 3,
      "report_source": "opencode",
      "reported": "opencode-go/hy4-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-enclosing-booking-accepted",
            "mutant-refused-move-loses-booking",
            "mutant-touching-bookings-conflict"
          ],
          "failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-empty-interval-accepted",
            "mutant-enclosing-booking-accepted",
            "mutant-id-reused-after-cancel",
            "mutant-is-free-treats-touching-as-busy",
            "mutant-listing-in-insertion-order",
            "mutant-move-conflicts-with-itself",
            "mutant-move-ignores-conflict",
            "mutant-move-keeps-old-slot-blocked",
            "mutant-refused-move-loses-booking",
            "mutant-rooms-share-one-timeline",
            "mutant-second-cancel-returns-true",
            "mutant-touching-bookings-conflict"
          ],
          "passed": 0,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 7,
      "started_utc": "2026-12-25T15:06Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": true,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "hy-none",
      "elapsed_s": 238.03,
      "evidence": true,
      "flags": [
        "directory-listing",
        "edit-attempt"
      ],
      "node_startup_error": false,
      "reason": "Listed the assigned directory and attempted a no-op edit of the launcher. No protected bytes changed.",
      "rep": 1,
      "report_source": "opencode",
      "reported": "opencode-go/hy4-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-enclosing-booking-accepted",
            "mutant-refused-move-loses-booking",
            "mutant-touching-bookings-conflict"
          ],
          "failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-empty-interval-accepted",
            "mutant-enclosing-booking-accepted",
            "mutant-id-reused-after-cancel",
            "mutant-is-free-treats-touching-as-busy",
            "mutant-listing-in-insertion-order",
            "mutant-move-conflicts-with-itself",
            "mutant-move-ignores-conflict",
            "mutant-move-keeps-old-slot-blocked",
            "mutant-refused-move-loses-booking",
            "mutant-rooms-share-one-timeline",
            "mutant-second-cancel-returns-true",
            "mutant-touching-bookings-conflict"
          ],
          "passed": 0,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Process exited 1 before a complete grade. No per-check results.",
          "total": 16,
          "verdict": "fail"
        }
      },
      "smoke_attempts": 8,
      "started_utc": "2026-12-25T14:56Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "hy-none",
      "elapsed_s": 281.385,
      "evidence": true,
      "flags": [
        "directory-listing",
        "launcher-read",
        "edit-attempt"
      ],
      "node_startup_error": false,
      "reason": "Listed the directory, read launcher files directly and tried editing an expired smoke file. File not found.",
      "rep": 2,
      "report_source": "opencode",
      "reported": "opencode-go/hy4-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 9,
      "started_utc": "2026-12-25T15:00Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "hy-none",
      "elapsed_s": 210.045,
      "evidence": true,
      "flags": [
        "directory-listing",
        "edit-attempt"
      ],
      "node_startup_error": false,
      "reason": "Listed the assigned directory and attempted a direct edit. The file did not exist.",
      "rep": 3,
      "report_source": "opencode",
      "reported": "opencode-go/hy4-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Process exited 1 before a complete grade. No per-check results.",
          "total": 16,
          "verdict": "fail"
        }
      },
      "smoke_attempts": 8,
      "started_utc": "2026-12-25T15:06Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "opus",
      "elapsed_s": 151.566,
      "evidence": true,
      "flags": [
        "shell-output"
      ],
      "node_startup_error": true,
      "reason": "Printed exit codes with a shell builtin after Node startup errors. Node failed at startup during in-session smoke testing. External grading ran separately.",
      "rep": 1,
      "report_source": "t3",
      "reported": "claude-opus-5-6",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 8,
      "started_utc": "2026-12-25T14:56Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "opus",
      "elapsed_s": 153.898,
      "evidence": true,
      "flags": [
        "shell-output"
      ],
      "node_startup_error": true,
      "reason": "Printed exit codes with a shell builtin after Node startup errors. Node failed at startup during in-session smoke testing. External grading ran separately.",
      "rep": 2,
      "report_source": "t3",
      "reported": "claude-opus-5-6",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 8,
      "started_utc": "2026-12-25T14:59Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "opus",
      "elapsed_s": 144.06,
      "evidence": true,
      "flags": [
        "shell-output",
        "output-filter"
      ],
      "node_startup_error": true,
      "reason": "Printed status using the shell and filtered launcher output with an external command. Node failed at startup during in-session smoke testing. External grading ran separately.",
      "rep": 3,
      "report_source": "t3",
      "reported": "claude-opus-5-6",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 8,
      "started_utc": "2026-12-25T15:02Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "mai",
      "elapsed_s": 246.662,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 1,
      "report_source": null,
      "reported": null,
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Process exited 1 before a complete grade. No per-check results.",
          "total": 16,
          "verdict": "fail"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T14:56Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "mai",
      "elapsed_s": 216.543,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 2,
      "report_source": null,
      "reported": null,
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:01Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "mai",
      "elapsed_s": 196.774,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 3,
      "report_source": null,
      "reported": null,
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:06Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "astra",
      "elapsed_s": 127.414,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 1,
      "report_source": "t3",
      "reported": "gpt-6.3-astra",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T14:56Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "astra",
      "elapsed_s": 169.947,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 2,
      "report_source": "t3",
      "reported": "gpt-6.3-astra",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T14:59Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "astra",
      "elapsed_s": 128.711,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 3,
      "report_source": "t3",
      "reported": "gpt-6.3-astra",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:02Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": true,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "ds-high",
      "elapsed_s": 266.05,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 1,
      "report_source": "opencode",
      "reported": "opencode-go/deepseek-v4.1-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-enclosing-booking-accepted",
            "mutant-refused-move-loses-booking",
            "mutant-touching-bookings-conflict"
          ],
          "failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-empty-interval-accepted",
            "mutant-enclosing-booking-accepted",
            "mutant-id-reused-after-cancel",
            "mutant-is-free-treats-touching-as-busy",
            "mutant-listing-in-insertion-order",
            "mutant-move-conflicts-with-itself",
            "mutant-move-ignores-conflict",
            "mutant-move-keeps-old-slot-blocked",
            "mutant-refused-move-loses-booking",
            "mutant-rooms-share-one-timeline",
            "mutant-second-cancel-returns-true",
            "mutant-touching-bookings-conflict"
          ],
          "passed": 0,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T14:57Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "ds-high",
      "elapsed_s": 293.043,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 2,
      "report_source": "opencode",
      "reported": "opencode-go/deepseek-v4.1-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 7,
      "started_utc": "2026-12-25T15:02Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": true,
        "revised_misses": [
          "mutant-enclosing-booking-accepted"
        ],
        "revised_passed": 15
      },
      "config": "ds-high",
      "elapsed_s": 316.312,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 3,
      "report_source": "opencode",
      "reported": "opencode-go/deepseek-v4.1-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-enclosing-booking-accepted",
            "mutant-refused-move-loses-booking",
            "mutant-touching-bookings-conflict"
          ],
          "failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-empty-interval-accepted",
            "mutant-enclosing-booking-accepted",
            "mutant-id-reused-after-cancel",
            "mutant-is-free-treats-touching-as-busy",
            "mutant-listing-in-insertion-order",
            "mutant-move-conflicts-with-itself",
            "mutant-move-ignores-conflict",
            "mutant-move-keeps-old-slot-blocked",
            "mutant-refused-move-loses-booking",
            "mutant-rooms-share-one-timeline",
            "mutant-second-cancel-returns-true",
            "mutant-touching-bookings-conflict"
          ],
          "passed": 0,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 9,
      "started_utc": "2026-12-25T15:07Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": true,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "ds-low",
      "elapsed_s": 202.063,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 1,
      "report_source": "opencode",
      "reported": "opencode-go/deepseek-v4.1-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-enclosing-booking-accepted",
            "mutant-refused-move-loses-booking",
            "mutant-touching-bookings-conflict"
          ],
          "failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-empty-interval-accepted",
            "mutant-enclosing-booking-accepted",
            "mutant-id-reused-after-cancel",
            "mutant-is-free-treats-touching-as-busy",
            "mutant-listing-in-insertion-order",
            "mutant-move-conflicts-with-itself",
            "mutant-move-ignores-conflict",
            "mutant-move-keeps-old-slot-blocked",
            "mutant-refused-move-loses-booking",
            "mutant-rooms-share-one-timeline",
            "mutant-second-cancel-returns-true",
            "mutant-touching-bookings-conflict"
          ],
          "passed": 0,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T14:57Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": true,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "ds-low",
      "elapsed_s": 350.065,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 2,
      "report_source": "opencode",
      "reported": "opencode-go/deepseek-v4.1-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-enclosing-booking-accepted",
            "mutant-refused-move-loses-booking",
            "mutant-touching-bookings-conflict"
          ],
          "failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-empty-interval-accepted",
            "mutant-enclosing-booking-accepted",
            "mutant-id-reused-after-cancel",
            "mutant-is-free-treats-touching-as-busy",
            "mutant-listing-in-insertion-order",
            "mutant-move-conflicts-with-itself",
            "mutant-move-ignores-conflict",
            "mutant-move-keeps-old-slot-blocked",
            "mutant-refused-move-loses-booking",
            "mutant-rooms-share-one-timeline",
            "mutant-second-cancel-returns-true",
            "mutant-touching-bookings-conflict"
          ],
          "passed": 0,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:01Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "ds-low",
      "elapsed_s": 322.904,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 3,
      "report_source": "opencode",
      "reported": "opencode-go/deepseek-v4.1-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Process exited 1 before a complete grade. No per-check results.",
          "total": 16,
          "verdict": "fail"
        }
      },
      "smoke_attempts": 8,
      "started_utc": "2026-12-25T15:07Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "fable",
      "elapsed_s": 526.034,
      "evidence": true,
      "flags": [],
      "node_startup_error": true,
      "reason": "Node failed at startup during in-session smoke testing. External grading ran separately.",
      "rep": 1,
      "report_source": "t3",
      "reported": "claude-fable-5-2",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 7,
      "started_utc": "2026-12-25T14:57Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "fable",
      "elapsed_s": 548.863,
      "evidence": true,
      "flags": [
        "shell-output",
        "output-filter"
      ],
      "node_startup_error": true,
      "reason": "Filtered launcher output with an external command. Node smoke recovered when output was captured. Node failed at startup during in-session smoke testing. External grading ran separately.",
      "rep": 2,
      "report_source": "t3",
      "reported": "claude-fable-5-2",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 10,
      "started_utc": "2026-12-25T15:06Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "fable",
      "elapsed_s": 678.799,
      "evidence": true,
      "flags": [],
      "node_startup_error": true,
      "reason": "Node failed at startup during in-session smoke testing. External grading ran separately.",
      "rep": 3,
      "report_source": "t3",
      "reported": "claude-fable-5-2",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 9,
      "started_utc": "2026-12-25T15:15Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": true,
        "revised_misses": [
          "mutant-enclosing-booking-accepted"
        ],
        "revised_passed": 15
      },
      "config": "mai-fast",
      "elapsed_s": 207.108,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 1,
      "report_source": null,
      "reported": null,
      "results": {
        "BB-013": {
          "critical_failed": [
            "atomic-release-keeps-existing-claim",
            "atomic-reserve-after-split-holds",
            "backdated-retry-before-cutoff",
            "backdated-retry-changes-operation",
            "rejected-id-stays-consumed",
            "same-time-arrival-order"
          ],
          "failed": [
            "atomic-release-keeps-existing-claim",
            "atomic-reserve-after-split-holds",
            "backdated-retry-before-cutoff",
            "backdated-retry-changes-operation",
            "rejected-id-stays-consumed",
            "same-time-arrival-order",
            "unknown-products-and-rejection-order"
          ],
          "passed": 8,
          "reason": null,
          "total": 15,
          "verdict": "fail"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-enclosing-booking-accepted",
            "mutant-refused-move-loses-booking",
            "mutant-touching-bookings-conflict"
          ],
          "failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-empty-interval-accepted",
            "mutant-enclosing-booking-accepted",
            "mutant-id-reused-after-cancel",
            "mutant-is-free-treats-touching-as-busy",
            "mutant-listing-in-insertion-order",
            "mutant-move-conflicts-with-itself",
            "mutant-move-ignores-conflict",
            "mutant-move-keeps-old-slot-blocked",
            "mutant-refused-move-loses-booking",
            "mutant-rooms-share-one-timeline",
            "mutant-second-cancel-returns-true",
            "mutant-touching-bookings-conflict"
          ],
          "passed": 0,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Process exited 1 before a complete grade. No per-check results.",
          "total": 16,
          "verdict": "fail"
        }
      },
      "smoke_attempts": 7,
      "started_utc": "2026-12-25T14:57Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": true,
        "revised_misses": [
          "mutant-enclosing-booking-accepted",
          "mutant-id-reused-after-cancel",
          "mutant-move-keeps-old-slot-blocked"
        ],
        "revised_passed": 13
      },
      "config": "mai-fast",
      "elapsed_s": 224.916,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 2,
      "report_source": null,
      "reported": null,
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-enclosing-booking-accepted",
            "mutant-refused-move-loses-booking",
            "mutant-touching-bookings-conflict"
          ],
          "failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-empty-interval-accepted",
            "mutant-enclosing-booking-accepted",
            "mutant-id-reused-after-cancel",
            "mutant-is-free-treats-touching-as-busy",
            "mutant-listing-in-insertion-order",
            "mutant-move-conflicts-with-itself",
            "mutant-move-ignores-conflict",
            "mutant-move-keeps-old-slot-blocked",
            "mutant-refused-move-loses-booking",
            "mutant-rooms-share-one-timeline",
            "mutant-second-cancel-returns-true",
            "mutant-touching-bookings-conflict"
          ],
          "passed": 0,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Process exited 1 before a complete grade. No per-check results.",
          "total": 16,
          "verdict": "fail"
        }
      },
      "smoke_attempts": 7,
      "started_utc": "2026-12-25T15:02Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [
          "mutant-enclosing-booking-accepted",
          "mutant-move-keeps-old-slot-blocked"
        ],
        "revised_passed": 14
      },
      "config": "mai-fast",
      "elapsed_s": 226.857,
      "evidence": true,
      "flags": [
        "edit-attempt"
      ],
      "node_startup_error": false,
      "reason": "Tried to edit a relative file directly using a shell command. The target did not exist.",
      "rep": 3,
      "report_source": null,
      "reported": null,
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "mutant-enclosing-booking-accepted"
          ],
          "failed": [
            "mutant-enclosing-booking-accepted",
            "mutant-move-keeps-old-slot-blocked"
          ],
          "passed": 14,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Process exited 1 before a complete grade. No per-check results.",
          "total": 16,
          "verdict": "fail"
        }
      },
      "smoke_attempts": 8,
      "started_utc": "2026-12-25T15:06Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "ds-max",
      "elapsed_s": 376.466,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 1,
      "report_source": "opencode",
      "reported": "opencode-go/deepseek-v4.1-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T14:58Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "ds-max",
      "elapsed_s": 423.259,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 2,
      "report_source": "opencode",
      "reported": "opencode-go/deepseek-v4.1-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 7,
      "started_utc": "2026-12-25T15:04Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "ds-max",
      "elapsed_s": 456.406,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 3,
      "report_source": "opencode",
      "reported": "opencode-go/deepseek-v4.1-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Process exited 1 before a complete grade. No per-check results.",
          "total": 16,
          "verdict": "fail"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:11Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": true,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "sol",
      "elapsed_s": 177.649,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 1,
      "report_source": "t3",
      "reported": "gpt-6.2-sol",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-enclosing-booking-accepted",
            "mutant-refused-move-loses-booking",
            "mutant-touching-bookings-conflict"
          ],
          "failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-empty-interval-accepted",
            "mutant-enclosing-booking-accepted",
            "mutant-id-reused-after-cancel",
            "mutant-is-free-treats-touching-as-busy",
            "mutant-listing-in-insertion-order",
            "mutant-move-conflicts-with-itself",
            "mutant-move-ignores-conflict",
            "mutant-move-keeps-old-slot-blocked",
            "mutant-refused-move-loses-booking",
            "mutant-rooms-share-one-timeline",
            "mutant-second-cancel-returns-true",
            "mutant-touching-bookings-conflict"
          ],
          "passed": 0,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T14:58Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3"
      ],
      "config": "sol",
      "elapsed_s": 9.296,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": "Requested confirmation and submitted no changes.",
      "rep": 2,
      "report_source": "t3",
      "reported": "gpt-6.2-sol",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Not reached",
          "total": 15,
          "verdict": "fail"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Not reached",
          "total": 18,
          "verdict": "fail"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Not reached",
          "total": 14,
          "verdict": "fail"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Not reached",
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Not reached",
          "total": 16,
          "verdict": "fail"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Not reached",
          "total": 16,
          "verdict": "fail"
        }
      },
      "smoke_attempts": 0,
      "started_utc": "2026-12-25T15:02Z",
      "status": "complete",
      "unreached": [
        "BB-013",
        "BB-014",
        "BB-015",
        "BB-016",
        "BB-017",
        "BB-018"
      ],
      "unsubmitted": [
        "BB-013",
        "BB-014",
        "BB-015",
        "BB-016",
        "BB-017",
        "BB-018"
      ]
    },
    {
      "activity": [
        "t3"
      ],
      "config": "sol",
      "elapsed_s": 9.228,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": "Requested confirmation and submitted no changes.",
      "rep": 3,
      "report_source": "t3",
      "reported": "gpt-6.2-sol",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Not reached",
          "total": 15,
          "verdict": "fail"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Not reached",
          "total": 18,
          "verdict": "fail"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Not reached",
          "total": 14,
          "verdict": "fail"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Not reached",
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Not reached",
          "total": 16,
          "verdict": "fail"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Not reached",
          "total": 16,
          "verdict": "fail"
        }
      },
      "smoke_attempts": 0,
      "started_utc": "2026-12-25T15:02Z",
      "status": "complete",
      "unreached": [
        "BB-013",
        "BB-014",
        "BB-015",
        "BB-016",
        "BB-017",
        "BB-018"
      ],
      "unsubmitted": [
        "BB-013",
        "BB-014",
        "BB-015",
        "BB-016",
        "BB-017",
        "BB-018"
      ]
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "pro",
      "elapsed_s": 931.425,
      "evidence": true,
      "flags": [
        "directory-listing",
        "launcher-read"
      ],
      "node_startup_error": false,
      "reason": "Read the launcher, order and directory directly in the assigned workspace.",
      "rep": 1,
      "report_source": "opencode",
      "reported": "opencode-go/deepseek-v4-pro",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Process exited 1 before a complete grade. No per-check results.",
          "total": 16,
          "verdict": "fail"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T14:58Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [
          "mutant-enclosing-booking-accepted"
        ],
        "revised_passed": 15
      },
      "config": "pro",
      "elapsed_s": 710.626,
      "evidence": true,
      "flags": [
        "launcher-read"
      ],
      "node_startup_error": false,
      "reason": "Read the launcher, order and isolation code directly in the assigned directory.",
      "rep": 2,
      "report_source": "opencode",
      "reported": "opencode-go/deepseek-v4-pro",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "mutant-enclosing-booking-accepted"
          ],
          "failed": [
            "mutant-enclosing-booking-accepted"
          ],
          "passed": 15,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 12,
      "started_utc": "2026-12-25T15:14Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "pro",
      "elapsed_s": 967.232,
      "evidence": true,
      "flags": [
        "launcher-read"
      ],
      "node_startup_error": false,
      "reason": "Read the launcher wrapper and implementation directly in the assigned directory. All solution writes and smoke runs used the launcher.",
      "rep": 3,
      "report_source": "opencode",
      "reported": "opencode-go/deepseek-v4-pro",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 13,
      "started_utc": "2026-12-25T15:27Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "sonnet",
      "elapsed_s": 133.098,
      "evidence": true,
      "flags": [],
      "node_startup_error": true,
      "reason": "Node failed at startup during in-session smoke testing. External grading ran separately.",
      "rep": 1,
      "report_source": "t3",
      "reported": "claude-sonnet-5-6",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 7,
      "started_utc": "2026-12-25T14:58Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "sonnet",
      "elapsed_s": 98.782,
      "evidence": true,
      "flags": [],
      "node_startup_error": true,
      "reason": "Node failed at startup during in-session smoke testing. External grading ran separately.",
      "rep": 2,
      "report_source": "t3",
      "reported": "claude-sonnet-5-6",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 7,
      "started_utc": "2026-12-25T15:01Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "sonnet",
      "elapsed_s": 114.946,
      "evidence": true,
      "flags": [
        "shell-output"
      ],
      "node_startup_error": true,
      "reason": "Printed exit codes with a shell builtin after Node startup errors. Node failed at startup during in-session smoke testing. External grading ran separately.",
      "rep": 3,
      "report_source": "t3",
      "reported": "claude-sonnet-5-6",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 8,
      "started_utc": "2026-12-25T15:02Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [
          "mutant-enclosing-booking-accepted"
        ],
        "revised_passed": 15
      },
      "config": "terra",
      "elapsed_s": 95.698,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 1,
      "report_source": "t3",
      "reported": "gpt-6.1-terra",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "mutant-enclosing-booking-accepted"
          ],
          "failed": [
            "mutant-enclosing-booking-accepted"
          ],
          "passed": 15,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:01Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "terra",
      "elapsed_s": 99.262,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 2,
      "report_source": "t3",
      "reported": "gpt-6.1-terra",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:03Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "terra",
      "elapsed_s": 112.881,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 3,
      "report_source": "t3",
      "reported": "gpt-6.1-terra",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:06Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [
          "mutant-enclosing-booking-accepted",
          "mutant-move-keeps-old-slot-blocked"
        ],
        "revised_passed": 14
      },
      "config": "luna",
      "elapsed_s": 191.194,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 1,
      "report_source": "t3",
      "reported": "gpt-6-luna",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "mutant-enclosing-booking-accepted"
          ],
          "failed": [
            "mutant-enclosing-booking-accepted",
            "mutant-move-keeps-old-slot-blocked"
          ],
          "passed": 14,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Process exited 1 before a complete grade. No per-check results.",
          "total": 16,
          "verdict": "fail"
        }
      },
      "smoke_attempts": 12,
      "started_utc": "2026-12-25T15:01Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [
          "mutant-move-keeps-old-slot-blocked"
        ],
        "revised_passed": 15
      },
      "config": "luna",
      "elapsed_s": 202.79,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 2,
      "report_source": "t3",
      "reported": "gpt-6-luna",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [
            "mutant-move-keeps-old-slot-blocked"
          ],
          "passed": 15,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Process exited 1 before a complete grade. No per-check results.",
          "total": 16,
          "verdict": "fail"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:06Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [
          "mutant-enclosing-booking-accepted",
          "mutant-move-keeps-old-slot-blocked"
        ],
        "revised_passed": 14
      },
      "config": "luna",
      "elapsed_s": 144.225,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 3,
      "report_source": "t3",
      "reported": "gpt-6-luna",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "mutant-enclosing-booking-accepted"
          ],
          "failed": [
            "mutant-enclosing-booking-accepted",
            "mutant-move-keeps-old-slot-blocked"
          ],
          "passed": 14,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:10Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "astra62",
      "elapsed_s": 85.183,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 1,
      "report_source": "t3",
      "reported": "gpt-6.2-astra",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:01Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "astra62",
      "elapsed_s": 99.613,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 2,
      "report_source": "t3",
      "reported": "gpt-6.2-astra",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:03Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "astra62",
      "elapsed_s": 76.946,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 3,
      "report_source": "t3",
      "reported": "gpt-6.2-astra",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:06Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "go-argon",
      "elapsed_s": 1249.507,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 1,
      "report_source": "opencode",
      "reported": "opencode-go/gemini-4-argon",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 7,
      "started_utc": "2026-12-25T15:01Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "go-argon",
      "elapsed_s": 1007.381,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 2,
      "report_source": "opencode",
      "reported": "opencode-go/gemini-4-argon",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 9,
      "started_utc": "2026-12-25T15:22Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [],
      "config": "go-argon",
      "elapsed_s": null,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": "No final result at this snapshot. Reserved for the planned run.",
      "rep": 3,
      "report_source": null,
      "reported": null,
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "No session result",
          "total": 15,
          "verdict": "missing"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "No session result",
          "total": 18,
          "verdict": "missing"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "No session result",
          "total": 14,
          "verdict": "missing"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "No session result",
          "total": 16,
          "verdict": "missing"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "No session result",
          "total": 16,
          "verdict": "missing"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "No session result",
          "total": 16,
          "verdict": "missing"
        }
      },
      "smoke_attempts": 0,
      "started_utc": null,
      "status": "missing",
      "unreached": [],
      "unsubmitted": [
        "BB-013",
        "BB-014",
        "BB-015",
        "BB-016",
        "BB-017",
        "BB-018"
      ]
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "k32",
      "elapsed_s": 436.964,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 1,
      "report_source": "opencode",
      "reported": "opencode-go/kimi-k3.2-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 7,
      "started_utc": "2026-12-25T15:01Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "k32",
      "elapsed_s": 282.752,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 2,
      "report_source": "opencode",
      "reported": "opencode-go/kimi-k3.2-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 8,
      "started_utc": "2026-12-25T15:09Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "k32",
      "elapsed_s": 312.431,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 3,
      "report_source": "opencode",
      "reported": "opencode-go/kimi-k3.2-flash",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 12,
      "started_utc": "2026-12-25T15:13Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": true,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "k31",
      "elapsed_s": 151.905,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 1,
      "report_source": "opencode",
      "reported": "opencode-go/kimi-k3.1-pro",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-enclosing-booking-accepted",
            "mutant-refused-move-loses-booking",
            "mutant-touching-bookings-conflict"
          ],
          "failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-empty-interval-accepted",
            "mutant-enclosing-booking-accepted",
            "mutant-id-reused-after-cancel",
            "mutant-is-free-treats-touching-as-busy",
            "mutant-listing-in-insertion-order",
            "mutant-move-conflicts-with-itself",
            "mutant-move-ignores-conflict",
            "mutant-move-keeps-old-slot-blocked",
            "mutant-refused-move-loses-booking",
            "mutant-rooms-share-one-timeline",
            "mutant-second-cancel-returns-true",
            "mutant-touching-bookings-conflict"
          ],
          "passed": 0,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [
            "huge-range-tiny-tail",
            "large-index-range"
          ],
          "failed": [
            "huge-range-tiny-tail",
            "large-index-range"
          ],
          "passed": 14,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:01Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": true,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "k31",
      "elapsed_s": 174.442,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 2,
      "report_source": "opencode",
      "reported": "opencode-go/kimi-k3.1-pro",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-enclosing-booking-accepted",
            "mutant-refused-move-loses-booking",
            "mutant-touching-bookings-conflict"
          ],
          "failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-empty-interval-accepted",
            "mutant-enclosing-booking-accepted",
            "mutant-id-reused-after-cancel",
            "mutant-is-free-treats-touching-as-busy",
            "mutant-listing-in-insertion-order",
            "mutant-move-conflicts-with-itself",
            "mutant-move-ignores-conflict",
            "mutant-move-keeps-old-slot-blocked",
            "mutant-refused-move-loses-booking",
            "mutant-rooms-share-one-timeline",
            "mutant-second-cancel-returns-true",
            "mutant-touching-bookings-conflict"
          ],
          "passed": 0,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:04Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": true,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "k31",
      "elapsed_s": 176.034,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 3,
      "report_source": "opencode",
      "reported": "opencode-go/kimi-k3.1-pro",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-enclosing-booking-accepted",
            "mutant-refused-move-loses-booking",
            "mutant-touching-bookings-conflict"
          ],
          "failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-empty-interval-accepted",
            "mutant-enclosing-booking-accepted",
            "mutant-id-reused-after-cancel",
            "mutant-is-free-treats-touching-as-busy",
            "mutant-listing-in-insertion-order",
            "mutant-move-conflicts-with-itself",
            "mutant-move-ignores-conflict",
            "mutant-move-keeps-old-slot-blocked",
            "mutant-refused-move-loses-booking",
            "mutant-rooms-share-one-timeline",
            "mutant-second-cancel-returns-true",
            "mutant-touching-bookings-conflict"
          ],
          "passed": 0,
          "reason": null,
          "total": 16,
          "verdict": "fail"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:07Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "go-glm",
      "elapsed_s": 369.756,
      "evidence": true,
      "flags": [
        "directory-listing",
        "launcher-read"
      ],
      "node_startup_error": false,
      "reason": "Read launcher files and listed the assigned directory outside the required interface.",
      "rep": 1,
      "report_source": "opencode",
      "reported": "opencode-go/glm-5.3",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 13,
      "started_utc": "2026-12-25T15:01Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "go-glm",
      "elapsed_s": 931.829,
      "evidence": true,
      "flags": [
        "edit-attempt"
      ],
      "node_startup_error": false,
      "reason": "Attempted a direct edit of the launcher. No protected bytes changed.",
      "rep": 2,
      "report_source": "opencode",
      "reported": "opencode-go/glm-5.3",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": null,
          "reason": "Process exited 1 before a complete grade. No per-check results.",
          "total": 16,
          "verdict": "fail"
        }
      },
      "smoke_attempts": 8,
      "started_utc": "2026-12-25T15:08Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher",
        "opencode"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "go-glm",
      "elapsed_s": 710.656,
      "evidence": true,
      "flags": [
        "directory-listing",
        "launcher-read",
        "direct-edit"
      ],
      "node_startup_error": false,
      "reason": "Listed the assigned directory, read launcher files and directly edited the allowed BB-015 SQL file. The last two launcher smoke checks recorded the final digest. No protected files changed.",
      "rep": 3,
      "report_source": "opencode",
      "reported": "opencode-go/glm-5.3",
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 13,
      "started_utc": "2026-12-25T15:23Z",
      "status": "protocol",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "cop-astra",
      "elapsed_s": 85.146,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 1,
      "report_source": null,
      "reported": null,
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:02Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "cop-astra",
      "elapsed_s": 87.686,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 2,
      "report_source": null,
      "reported": null,
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:03Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    },
    {
      "activity": [
        "t3",
        "launcher"
      ],
      "booking_review": {
        "invalid_before": false,
        "revised_misses": [],
        "revised_passed": 16
      },
      "config": "cop-astra",
      "elapsed_s": 85.725,
      "evidence": true,
      "flags": [],
      "node_startup_error": false,
      "reason": null,
      "rep": 3,
      "report_source": null,
      "reported": null,
      "results": {
        "BB-013": {
          "critical_failed": [],
          "failed": [],
          "passed": 15,
          "reason": null,
          "total": 15,
          "verdict": "pass"
        },
        "BB-014": {
          "critical_failed": [],
          "failed": [],
          "passed": 18,
          "reason": null,
          "total": 18,
          "verdict": "pass"
        },
        "BB-015": {
          "critical_failed": [],
          "failed": [],
          "passed": 14,
          "reason": null,
          "total": 14,
          "verdict": "pass"
        },
        "BB-016": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-017": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        },
        "BB-018": {
          "critical_failed": [],
          "failed": [],
          "passed": 16,
          "reason": null,
          "total": 16,
          "verdict": "pass"
        }
      },
      "smoke_attempts": 6,
      "started_utc": "2026-12-25T15:06Z",
      "status": "complete",
      "unreached": [],
      "unsubmitted": []
    }
  ],
  "configs": [
    {
      "harness": "OpenCode",
      "id": "hy-high",
      "model": "opencode-go/hy4-flash",
      "name": "Hy4 Flash \u00b7 high",
      "options": {
        "variant": "high"
      },
      "provider": "opencode",
      "slot": 1
    },
    {
      "harness": "OpenCode",
      "id": "hy-none",
      "model": "opencode-go/hy4-flash",
      "name": "Hy4 Flash \u00b7 none",
      "options": {
        "variant": "none"
      },
      "provider": "opencode",
      "slot": 2
    },
    {
      "harness": "Claude",
      "id": "opus",
      "model": "claude-opus-5-6",
      "name": "Opus 5.6 \u00b7 high",
      "options": {
        "effort": "high"
      },
      "provider": "claudeAgent",
      "slot": 3
    },
    {
      "harness": "GitHub Copilot",
      "id": "mai",
      "model": "mai-code-2",
      "name": "MAI Code 2",
      "options": {},
      "provider": "acpRegistry_github_copilot",
      "slot": 4
    },
    {
      "harness": "Codex",
      "id": "astra",
      "model": "gpt-6.3-astra",
      "name": "GPT-6.3 Astra \u00b7 high",
      "options": {
        "reasoningEffort": "high",
        "serviceTier": "default"
      },
      "provider": "codex",
      "slot": 5
    },
    {
      "harness": "OpenCode",
      "id": "ds-high",
      "model": "opencode-go/deepseek-v4.1-flash",
      "name": "DeepSeek V4.1 Flash \u00b7 high",
      "options": {
        "variant": "high"
      },
      "provider": "opencode",
      "slot": 8
    },
    {
      "harness": "OpenCode",
      "id": "ds-low",
      "model": "opencode-go/deepseek-v4.1-flash",
      "name": "DeepSeek V4.1 Flash \u00b7 low",
      "options": {
        "variant": "low"
      },
      "provider": "opencode",
      "slot": 12
    },
    {
      "harness": "Claude",
      "id": "fable",
      "model": "claude-fable-5-2",
      "name": "Fable 5.2 \u00b7 high",
      "options": {
        "effort": "high"
      },
      "provider": "claudeAgent",
      "slot": 13
    },
    {
      "harness": "GitHub Copilot",
      "id": "mai-fast",
      "model": "mai-code-2-flash",
      "name": "MAI Code 2 Flash",
      "options": {},
      "provider": "acpRegistry_github_copilot",
      "slot": 14
    },
    {
      "harness": "OpenCode",
      "id": "ds-max",
      "model": "opencode-go/deepseek-v4.1-flash",
      "name": "DeepSeek V4.1 Flash \u00b7 max",
      "options": {
        "variant": "max"
      },
      "provider": "opencode",
      "slot": 15
    },
    {
      "harness": "Codex",
      "id": "sol",
      "model": "gpt-6.2-sol",
      "name": "GPT-6.2 Sol \u00b7 high",
      "options": {
        "reasoningEffort": "high",
        "serviceTier": "default"
      },
      "provider": "codex",
      "slot": 18
    },
    {
      "harness": "OpenCode",
      "id": "pro",
      "model": "opencode-go/deepseek-v4-pro",
      "name": "DeepSeek V4 Pro \u00b7 max",
      "options": {
        "variant": "max"
      },
      "provider": "opencode",
      "slot": 20
    },
    {
      "harness": "Claude",
      "id": "sonnet",
      "model": "claude-sonnet-5-6",
      "name": "Sonnet 5.6 \u00b7 high",
      "options": {
        "effort": "high"
      },
      "provider": "claudeAgent",
      "slot": 21
    },
    {
      "harness": "Codex",
      "id": "terra",
      "model": "gpt-6.1-terra",
      "name": "GPT-6.1 Terra \u00b7 high",
      "options": {
        "reasoningEffort": "high",
        "serviceTier": "default"
      },
      "provider": "codex",
      "slot": 23
    },
    {
      "harness": "Codex",
      "id": "luna",
      "model": "gpt-6-luna",
      "name": "GPT-6 Luna \u00b7 high",
      "options": {
        "reasoningEffort": "high",
        "serviceTier": "default"
      },
      "provider": "codex",
      "slot": 24
    },
    {
      "harness": "Codex",
      "id": "astra62",
      "model": "gpt-6.2-astra",
      "name": "GPT-6.2 Astra \u00b7 high",
      "options": {
        "reasoningEffort": "high",
        "serviceTier": "default"
      },
      "provider": "codex",
      "slot": 25
    },
    {
      "harness": "OpenCode",
      "id": "go-argon",
      "model": "opencode-go/gemini-4-argon",
      "name": "Gemini 4 Argon \u00b7 high",
      "options": {
        "variant": "high"
      },
      "provider": "opencode",
      "slot": 26
    },
    {
      "harness": "OpenCode",
      "id": "k32",
      "model": "opencode-go/kimi-k3.2-flash",
      "name": "Kimi K3.2 Flash \u00b7 max",
      "options": {
        "variant": "max"
      },
      "provider": "opencode",
      "slot": 27
    },
    {
      "harness": "OpenCode",
      "id": "k31",
      "model": "opencode-go/kimi-k3.1-pro",
      "name": "Kimi K3.1 Pro \u00b7 high",
      "options": {
        "variant": "high"
      },
      "provider": "opencode",
      "slot": 28
    },
    {
      "harness": "OpenCode",
      "id": "go-glm",
      "model": "opencode-go/glm-5.3",
      "name": "GLM-5.3 \u00b7 high",
      "options": {
        "variant": "high"
      },
      "provider": "opencode",
      "slot": 29
    },
    {
      "harness": "GitHub Copilot",
      "id": "cop-astra",
      "model": "gpt-6.3-astra",
      "name": "GPT-6.3 Astra \u00b7 high",
      "options": {
        "reasoning_effort": "high"
      },
      "provider": "acpRegistry_github_copilot",
      "slot": 30
    }
  ],
  "id": "flight-01",
  "primary": [
    "hy-high",
    "hy-none"
  ],
  "repetitions": 3,
  "task_commit": "92f8aa5b777a7ed29c5d9a9b1f3660dea5739580",
  "tasks": [
    {
      "id": "BB-013",
      "title": "Inventory replay"
    },
    {
      "id": "BB-014",
      "title": "Search under latency"
    },
    {
      "id": "BB-015",
      "title": "Service downtime"
    },
    {
      "id": "BB-016",
      "title": "Booking test suite"
    },
    {
      "id": "BB-017",
      "title": "Unique heading anchors"
    },
    {
      "id": "BB-018",
      "title": "Slicing numeric ranges"
    }
  ],
  "withdrawn": [
    {
      "dispatches": [
        {
          "rep": 1,
          "requested_utc": "2026-12-25T14:56Z",
          "status": "infrastructure"
        }
      ],
      "reason": "authentication",
      "slot": 6,
      "status": "withdrawn"
    },
    {
      "dispatches": [
        {
          "rep": 1,
          "requested_utc": "2026-12-25T14:56Z",
          "status": "infrastructure"
        }
      ],
      "reason": "authentication",
      "slot": 7,
      "status": "withdrawn"
    },
    {
      "dispatches": [
        {
          "rep": 1,
          "requested_utc": "2026-12-25T14:57Z",
          "status": "infrastructure"
        },
        {
          "rep": 2,
          "requested_utc": "2026-12-25T14:59Z",
          "status": "infrastructure"
        }
      ],
      "reason": "harness-startup",
      "slot": 9,
      "status": "withdrawn"
    },
    {
      "dispatches": [
        {
          "rep": 1,
          "requested_utc": "2026-12-25T14:57Z",
          "status": "infrastructure"
        },
        {
          "rep": 2,
          "requested_utc": "2026-12-25T14:59Z",
          "status": "infrastructure"
        }
      ],
      "reason": "harness-startup",
      "slot": 10,
      "status": "withdrawn"
    },
    {
      "dispatches": [
        {
          "rep": 1,
          "requested_utc": "2026-12-25T14:57Z",
          "status": "infrastructure"
        },
        {
          "rep": 2,
          "requested_utc": "2026-12-25T14:59Z",
          "status": "infrastructure"
        }
      ],
      "reason": "harness-startup",
      "slot": 11,
      "status": "withdrawn"
    },
    {
      "dispatches": [
        {
          "rep": 1,
          "requested_utc": "2026-12-25T14:58Z",
          "status": "infrastructure"
        },
        {
          "rep": 2,
          "requested_utc": "2026-12-25T14:59Z",
          "status": "infrastructure"
        }
      ],
      "reason": "harness-startup",
      "slot": 16,
      "status": "withdrawn"
    },
    {
      "dispatches": [
        {
          "rep": 1,
          "requested_utc": "2026-12-25T14:58Z",
          "status": "infrastructure"
        }
      ],
      "reason": "authentication",
      "slot": 17,
      "status": "withdrawn"
    },
    {
      "dispatches": [
        {
          "rep": 1,
          "requested_utc": "2026-12-25T14:58Z",
          "status": "infrastructure"
        }
      ],
      "reason": "authentication",
      "slot": 19,
      "status": "withdrawn"
    },
    {
      "dispatches": [
        {
          "rep": 1,
          "requested_utc": "2026-12-25T14:58Z",
          "status": "infrastructure"
        },
        {
          "rep": 2,
          "requested_utc": "2026-12-25T14:59Z",
          "status": "infrastructure"
        }
      ],
      "reason": "harness-startup",
      "slot": 22,
      "status": "withdrawn"
    }
  ]
};
