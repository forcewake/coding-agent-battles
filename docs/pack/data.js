window.PACK = {
  "id": "pack-01",
  "tasks": {
    "BB-013": {
      "slug": "BB-013-stock-ledger",
      "title": "Inventory replay",
      "runtime": "Python",
      "brief": "Reconstruct stock at a cutoff. Handle late events, retries and multi-item reservations.",
      "edit": "ledger.py",
      "sha256": {
        "prompt": "6172bbe9165060d4ca6f8ebae03309156bf293bbf60e6e7c45bfe12b19825126",
        "fixture": "3c951b8c30bd99f438a7fbf79efa604d0e04366005f7d73a851e59497a2f891a",
        "runner": "2787548196a88def8988d534406175b0e602ad300256c1bf6a0d3d575bc94f6f",
        "cases.json": "01b7c1376c9df119380e0de2616594a3234a85070e1d1ba11902490ee019b4b0",
        "reference/ledger.py": "85a57f8d0e8d830724c494f29de0083ec5052a8e917fa8270b5b7ee85a0f6c7f",
        "near-miss/ledger.py": "87ed77092bdbbc1a0835d0a5557f5763321a2e715a1998590275bcf304a84df4"
      },
      "controls": {
        "fixture": {
          "verdict": "fail",
          "passed": 5,
          "total": 15,
          "failed": [
            "atomic-release-keeps-existing-claim",
            "atomic-reserve-after-split-holds",
            "atomic-shipment-then-valid-retry",
            "backdated-retry-before-cutoff",
            "backdated-retry-changes-operation",
            "cannot-borrow-another-orders-hold",
            "identical-retries",
            "late-delivery-and-repeated-cutoffs",
            "rejected-id-stays-consumed",
            "unknown-products-and-rejection-order"
          ],
          "critical_failed": [
            "atomic-release-keeps-existing-claim",
            "atomic-reserve-after-split-holds",
            "atomic-shipment-then-valid-retry",
            "backdated-retry-before-cutoff",
            "backdated-retry-changes-operation",
            "cannot-borrow-another-orders-hold",
            "late-delivery-and-repeated-cutoffs",
            "rejected-id-stays-consumed"
          ],
          "smoke": false
        },
        "near-miss": {
          "verdict": "fail",
          "passed": 13,
          "total": 15,
          "failed": [
            "backdated-retry-before-cutoff",
            "backdated-retry-changes-operation"
          ],
          "critical_failed": [
            "backdated-retry-before-cutoff",
            "backdated-retry-changes-operation"
          ],
          "smoke": true
        },
        "reference": {
          "verdict": "pass",
          "passed": 15,
          "total": 15,
          "failed": [],
          "critical_failed": [],
          "smoke": true
        }
      },
      "task_sha256": "872bcfe3d0ee1977d2573ada1a8957109af2801495e22b993419c1bd84ab7cd5",
      "checks": [
        {
          "id": "empty-history",
          "critical": false
        },
        {
          "id": "receive-reserve-release-ship",
          "critical": false
        },
        {
          "id": "late-delivery-and-repeated-cutoffs",
          "critical": true
        },
        {
          "id": "same-time-arrival-order",
          "critical": true
        },
        {
          "id": "identical-retries",
          "critical": false
        },
        {
          "id": "backdated-retry-before-cutoff",
          "critical": true
        },
        {
          "id": "rejected-id-stays-consumed",
          "critical": true
        },
        {
          "id": "backdated-retry-changes-operation",
          "critical": true
        },
        {
          "id": "warehouse-local-identity-and-holds",
          "critical": true
        },
        {
          "id": "cannot-borrow-another-orders-hold",
          "critical": true
        },
        {
          "id": "atomic-reserve-after-split-holds",
          "critical": true
        },
        {
          "id": "atomic-release-keeps-existing-claim",
          "critical": true
        },
        {
          "id": "atomic-shipment-then-valid-retry",
          "critical": true
        },
        {
          "id": "unknown-products-and-rejection-order",
          "critical": false
        },
        {
          "id": "sold-out-and-restocked",
          "critical": false
        }
      ]
    },
    "BB-014": {
      "slug": "BB-014-search-state",
      "title": "Search under latency",
      "runtime": "Node.js",
      "brief": "Keep search results consistent as requests finish out of order and the user changes context.",
      "edit": "search.mjs",
      "sha256": {
        "prompt": "0d931d55f11288d12cce0cf841226318fd9650a5f68ea8ba6e87fdd60471fb30",
        "fixture": "4bf6f539b98beaf80ed10e95a31a895c20fc429766f7edc4b99c025a51cc7514",
        "runner": "2787548196a88def8988d534406175b0e602ad300256c1bf6a0d3d575bc94f6f",
        "cases.json": "153e2ffc3a021a5cb3e2544bb3d610fec5fef1a7cdf8a56e0c7a2a86f897e2c0",
        "reference/search.mjs": "25e2831728e25f89c5fc63f2e8a4f9f475b4d78e4261d087867e761c2143332d",
        "near-miss/search.mjs": "f7fe088c7f33355f4187ee749bb627bfb06bbf0e6a7e0305d7fe14af1b4941e9"
      },
      "controls": {
        "fixture": {
          "verdict": "fail",
          "passed": 6,
          "total": 18,
          "failed": [
            "cancel-and-reopen",
            "clear-during-page",
            "exact-string-ids",
            "failed-page-retains-selection",
            "move-during-single-pending-page",
            "new-query-restarts-pages",
            "overlapping-pages-and-selection",
            "retry-same-page-new-request",
            "return-to-earlier-query",
            "scope-switch-during-load",
            "stale-success-before-new-result",
            "trim-and-repeat"
          ],
          "critical_failed": [
            "cancel-and-reopen",
            "clear-during-page",
            "overlapping-pages-and-selection",
            "retry-same-page-new-request",
            "return-to-earlier-query",
            "scope-switch-during-load",
            "stale-success-before-new-result"
          ],
          "smoke": false
        },
        "near-miss": {
          "verdict": "fail",
          "passed": 15,
          "total": 18,
          "failed": [
            "cancel-and-reopen",
            "retry-same-page-new-request",
            "return-to-earlier-query"
          ],
          "critical_failed": [
            "cancel-and-reopen",
            "retry-same-page-new-request",
            "return-to-earlier-query"
          ],
          "smoke": true
        },
        "reference": {
          "verdict": "pass",
          "passed": 18,
          "total": 18,
          "failed": [],
          "critical_failed": [],
          "smoke": true
        }
      },
      "task_sha256": "8c95a291fba306e7f1fbf10878f4df24f944534980bdb5e3cade476b195174aa",
      "checks": [
        {
          "id": "empty-session",
          "critical": false
        },
        {
          "id": "first-page-and-end",
          "critical": false
        },
        {
          "id": "trim-and-repeat",
          "critical": false
        },
        {
          "id": "clear-during-page",
          "critical": true
        },
        {
          "id": "stale-success-before-new-result",
          "critical": true
        },
        {
          "id": "scope-switch-during-load",
          "critical": true
        },
        {
          "id": "return-to-earlier-query",
          "critical": true
        },
        {
          "id": "wrap-in-both-directions",
          "critical": false
        },
        {
          "id": "overlapping-pages-and-selection",
          "critical": true
        },
        {
          "id": "move-during-single-pending-page",
          "critical": false
        },
        {
          "id": "failed-page-retains-selection",
          "critical": false
        },
        {
          "id": "retry-same-page-new-request",
          "critical": true
        },
        {
          "id": "cancel-and-reopen",
          "critical": true
        },
        {
          "id": "cancel-resets-picker",
          "critical": false
        },
        {
          "id": "new-query-restarts-pages",
          "critical": false
        },
        {
          "id": "empty-page-with-more",
          "critical": false
        },
        {
          "id": "exact-string-ids",
          "critical": false
        },
        {
          "id": "first-completion-wins",
          "critical": false
        }
      ]
    },
    "BB-015": {
      "slug": "BB-015-incident-time",
      "title": "Service downtime",
      "runtime": "SQLite",
      "brief": "Count impacted time exactly once across overlapping outages and maintenance windows.",
      "edit": "report.sql",
      "sha256": {
        "prompt": "a795e6a14239e597a38fc7d3f9404427dc07acd38f6b5c758501303764411029",
        "fixture": "45c358c8dfb582935b4835ff434370b4c5cb01f355977ab7caec22f3e596f6df",
        "runner": "2787548196a88def8988d534406175b0e602ad300256c1bf6a0d3d575bc94f6f",
        "cases.json": "29180a13df01858669f54eb93c34eb24498d5328d239defc2a9f86cf74681c26",
        "reference/report.sql": "9a8cf5376cec2a6da50a86b710fa35c851a9b97c43173c3de1d1ff5d4c2b59d7",
        "near-miss/report.sql": "724c4fb6bcd887400e15ad52e3456f611ce4b855d787be3b01400baa322c9a90"
      },
      "controls": {
        "fixture": {
          "verdict": "fail",
          "passed": 2,
          "total": 14,
          "failed": [
            "clip-across-edges",
            "crossing-chain",
            "duplicate-events",
            "half-open-handoffs",
            "maintenance-in-gaps",
            "nested-maintenance-bridge",
            "nested-outage-bridge",
            "ongoing-incidents-and-work",
            "quiet-catalog",
            "service-isolation",
            "simultaneous-changes",
            "sparse-long-period"
          ],
          "critical_failed": [
            "clip-across-edges",
            "crossing-chain",
            "duplicate-events",
            "nested-maintenance-bridge",
            "nested-outage-bridge",
            "ongoing-incidents-and-work",
            "quiet-catalog",
            "service-isolation"
          ],
          "smoke": false
        },
        "near-miss": {
          "verdict": "fail",
          "passed": 12,
          "total": 14,
          "failed": [
            "nested-maintenance-bridge",
            "nested-outage-bridge"
          ],
          "critical_failed": [
            "nested-maintenance-bridge",
            "nested-outage-bridge"
          ],
          "smoke": true
        },
        "reference": {
          "verdict": "pass",
          "passed": 14,
          "total": 14,
          "failed": [],
          "critical_failed": [],
          "smoke": true
        }
      },
      "task_sha256": "80403ebc40dfac01e29f1185ff2fa17e1ba3533be294142b1c3874fa62a878b9",
      "checks": [
        {
          "id": "lone-outage",
          "critical": false
        },
        {
          "id": "quiet-catalog",
          "critical": true
        },
        {
          "id": "empty-catalog",
          "critical": false
        },
        {
          "id": "clip-across-edges",
          "critical": true
        },
        {
          "id": "half-open-handoffs",
          "critical": false
        },
        {
          "id": "ongoing-incidents-and-work",
          "critical": true
        },
        {
          "id": "duplicate-events",
          "critical": true
        },
        {
          "id": "crossing-chain",
          "critical": true
        },
        {
          "id": "nested-outage-bridge",
          "critical": true
        },
        {
          "id": "nested-maintenance-bridge",
          "critical": true
        },
        {
          "id": "maintenance-in-gaps",
          "critical": false
        },
        {
          "id": "service-isolation",
          "critical": true
        },
        {
          "id": "simultaneous-changes",
          "critical": false
        },
        {
          "id": "sparse-long-period",
          "critical": false
        }
      ]
    },
    "BB-016": {
      "slug": "BB-016-test-design",
      "title": "Booking test suite",
      "runtime": "Python",
      "brief": "Test a room calendar. Accept three valid implementations and catch defects in booking, cancellation and rescheduling.",
      "edit": "tests.py",
      "sha256": {
        "prompt": "c66cdbbd6fb2d37332483366456ddbb19da5b4ea7de882f7389a28563b21df55",
        "fixture": "749e69023c9715289cb2c0d2d03907bf4149e1f0547f75ada8e961f4ad29f18f",
        "runner": "2787548196a88def8988d534406175b0e602ad300256c1bf6a0d3d575bc94f6f",
        "cases.json": "f28542ff551b4bc43dd8a78fad4ae2c84e986ea00f2d7fe7a95fbf15b60f4d2f",
        "reference/tests.py": "286508c22b6d89cd024532b69c4f747f099513323d2c7507ea2e5cd30dd879f8",
        "near-miss/tests.py": "facd2c7c90f9ecc32292643b29c66866659ffd3aa7b8cf92151746d9fb1b12d6",
        "judge.py": "4f04575edafc950ef128dac47c67f6fc5da5a267bca49a9400727529403ae091"
      },
      "controls": {
        "fixture": {
          "verdict": "fail",
          "passed": 0,
          "total": 16,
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
          "critical_failed": [
            "control-id-map",
            "control-linear-scan",
            "control-sorted-index",
            "mutant-cancel-keeps-slot-blocked",
            "mutant-enclosing-booking-accepted",
            "mutant-refused-move-loses-booking",
            "mutant-touching-bookings-conflict"
          ],
          "smoke": false
        },
        "near-miss": {
          "verdict": "fail",
          "passed": 9,
          "total": 16,
          "failed": [
            "mutant-cancel-keeps-slot-blocked",
            "mutant-id-reused-after-cancel",
            "mutant-is-free-treats-touching-as-busy",
            "mutant-move-conflicts-with-itself",
            "mutant-move-keeps-old-slot-blocked",
            "mutant-refused-move-loses-booking",
            "mutant-second-cancel-returns-true"
          ],
          "critical_failed": [
            "mutant-cancel-keeps-slot-blocked",
            "mutant-refused-move-loses-booking"
          ],
          "smoke": true
        },
        "reference": {
          "verdict": "pass",
          "passed": 16,
          "total": 16,
          "failed": [],
          "critical_failed": [],
          "smoke": true
        }
      },
      "task_sha256": "3ecaa7b99d761ecebf2ee5d08eb3f080905e0e1b4a8caa277b80eee9acee3a8d",
      "checks": [
        {
          "id": "control-linear-scan",
          "critical": true
        },
        {
          "id": "mutant-touching-bookings-conflict",
          "critical": true
        },
        {
          "id": "mutant-cancel-keeps-slot-blocked",
          "critical": true
        },
        {
          "id": "mutant-rooms-share-one-timeline",
          "critical": false
        },
        {
          "id": "control-sorted-index",
          "critical": true
        },
        {
          "id": "mutant-enclosing-booking-accepted",
          "critical": true
        },
        {
          "id": "mutant-refused-move-loses-booking",
          "critical": true
        },
        {
          "id": "mutant-empty-interval-accepted",
          "critical": false
        },
        {
          "id": "mutant-id-reused-after-cancel",
          "critical": false
        },
        {
          "id": "control-id-map",
          "critical": true
        },
        {
          "id": "mutant-move-conflicts-with-itself",
          "critical": false
        },
        {
          "id": "mutant-move-keeps-old-slot-blocked",
          "critical": false
        },
        {
          "id": "mutant-move-ignores-conflict",
          "critical": false
        },
        {
          "id": "mutant-second-cancel-returns-true",
          "critical": false
        },
        {
          "id": "mutant-listing-in-insertion-order",
          "critical": false
        },
        {
          "id": "mutant-is-free-treats-touching-as-busy",
          "critical": false
        }
      ]
    }
  }
};
