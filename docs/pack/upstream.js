window.UPSTREAM = {
  "id": "pack-02",
  "tasks": {
    "BB-017": {
      "slug": "BB-017-upstream-js",
      "title": "Unique heading anchors",
      "runtime": "Node.js",
      "brief": "Resolve collisions between generated anchors and literal headings across pages.",
      "edit": "solve.mjs",
      "sha256": {
        "prompt": "3c282f17faee98b5df47fdd75bc11e03d51f9e08dbcef0134e3972b13ff64690",
        "fixture": "465758fb82e760dc60b67c7483c33759d8b3adb7a05c4f1ae05029982a411066",
        "runner": "2787548196a88def8988d534406175b0e602ad300256c1bf6a0d3d575bc94f6f",
        "cases.json": "efdcfdd7587d13e720ddf44f9967a5d48b670e694ad252eadad23896e4de5014",
        "reference/solve.mjs": "c581df3368d67abefc4138d322b0683c7debc217ecad99d5eb8b836bb2c20dfb",
        "near-miss/solve.mjs": "956842dcd3063d2fae9b8b646c15272208f541b0527847936266120cc5119373",
        "PROVENANCE.md": "c6897f1bc101f7201bf358516f95223bcad0853c0cda8c4778754d812434adb4"
      },
      "controls": {
        "fixture": {
          "verdict": "fail",
          "passed": 7,
          "total": 16,
          "failed": [
            "case-insensitive-collision",
            "collision-inside-suffixed-family",
            "fill-gap-before-later-literal",
            "generated-then-literal",
            "interleaved-families",
            "literal-before-its-base",
            "literal-then-generated",
            "reset-releases-every-anchor",
            "skip-several-taken-suffixes"
          ],
          "critical_failed": [
            "case-insensitive-collision",
            "collision-inside-suffixed-family",
            "fill-gap-before-later-literal",
            "generated-then-literal",
            "interleaved-families",
            "literal-before-its-base",
            "literal-then-generated",
            "reset-releases-every-anchor",
            "skip-several-taken-suffixes"
          ],
          "smoke": false
        },
        "near-miss": {
          "verdict": "fail",
          "passed": 9,
          "total": 16,
          "failed": [
            "case-insensitive-collision",
            "fill-gap-before-later-literal",
            "interleaved-families",
            "literal-before-its-base",
            "literal-then-generated",
            "reset-releases-every-anchor",
            "skip-several-taken-suffixes"
          ],
          "critical_failed": [
            "case-insensitive-collision",
            "fill-gap-before-later-literal",
            "interleaved-families",
            "literal-before-its-base",
            "literal-then-generated",
            "reset-releases-every-anchor",
            "skip-several-taken-suffixes"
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
      "task_sha256": "315282c006dfdbcbd3be4512cc2974150b0765d52eb8adae63f45410eb5ede2b",
      "checks": [
        {
          "id": "empty-page",
          "critical": false
        },
        {
          "id": "distinct-headings-normalized",
          "critical": false
        },
        {
          "id": "plain-repeats",
          "critical": false
        },
        {
          "id": "generated-then-literal",
          "critical": true
        },
        {
          "id": "literal-then-generated",
          "critical": true
        },
        {
          "id": "skip-several-taken-suffixes",
          "critical": true
        },
        {
          "id": "case-insensitive-collision",
          "critical": true
        },
        {
          "id": "literal-before-its-base",
          "critical": true
        },
        {
          "id": "fill-gap-before-later-literal",
          "critical": true
        },
        {
          "id": "collision-inside-suffixed-family",
          "critical": true
        },
        {
          "id": "interleaved-families",
          "critical": true
        },
        {
          "id": "reset-releases-every-anchor",
          "critical": true
        },
        {
          "id": "empty-slugs-are-not-numbered",
          "critical": false
        },
        {
          "id": "repeat-keeps-its-own-case",
          "critical": false
        },
        {
          "id": "object-property-names",
          "critical": false
        },
        {
          "id": "leading-zero-is-distinct",
          "critical": false
        }
      ]
    },
    "BB-018": {
      "slug": "BB-018-upstream-py",
      "title": "Slicing numeric ranges",
      "runtime": "Python",
      "brief": "Sample exact numeric ranges after chained slices, including reverse traversal and enormous index spaces.",
      "edit": "solve.py",
      "sha256": {
        "prompt": "baf40f37ec1ccc0b145deb4378c99b23bc3f5c72ecbc8b52bb8f8af26c6af8e2",
        "fixture": "f996e7cb3815ac931294e453bcc694d114847ea08540998139d5bbe6de7c5562",
        "runner": "2787548196a88def8988d534406175b0e602ad300256c1bf6a0d3d575bc94f6f",
        "cases.json": "9aca9ed67c3792fe90da75660a22635f54a3f63fe5d4ef1250726f74c2a5ec05",
        "reference/solve.py": "89aa6b836479f6c997c5473a2219b39551ea2a759520c9a5dd4a914257f6e615",
        "near-miss/solve.py": "a45523e15dc03148f4b8df379982c694fdd27cfe71d65c1621def8530d002979",
        "PROVENANCE.md": "e1e95dae2b3144edbcfe5c81a3e2773f34e7dfdbbe9c4dc1a49b1b3ee1369dbf"
      },
      "controls": {
        "fixture": {
          "verdict": "fail",
          "passed": 8,
          "total": 16,
          "failed": [
            "clipped-both-descending",
            "full-reverse-descending",
            "full-reverse-fraction",
            "huge-range-tiny-tail",
            "large-index-range",
            "reverse-clamp-start",
            "reverse-clamp-stop",
            "reverse-stride-then-slice"
          ],
          "critical_failed": [
            "clipped-both-descending",
            "full-reverse-descending",
            "full-reverse-fraction",
            "huge-range-tiny-tail",
            "large-index-range",
            "reverse-clamp-start",
            "reverse-clamp-stop",
            "reverse-stride-then-slice"
          ],
          "smoke": false
        },
        "near-miss": {
          "verdict": "fail",
          "passed": 13,
          "total": 16,
          "failed": [
            "clipped-both-descending",
            "reverse-clamp-start",
            "reverse-clamp-stop"
          ],
          "critical_failed": [
            "clipped-both-descending",
            "reverse-clamp-start",
            "reverse-clamp-stop"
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
      "task_sha256": "60b75da19239c59fcd41ddca96c6cae7ebe6bd98adbcd4c1defa7080fd4b699b",
      "checks": [
        {
          "id": "empty-source",
          "critical": false
        },
        {
          "id": "unsliced-repeated-index",
          "critical": false
        },
        {
          "id": "stride-with-omitted-end",
          "critical": false
        },
        {
          "id": "full-reverse-descending",
          "critical": true
        },
        {
          "id": "full-reverse-fraction",
          "critical": true
        },
        {
          "id": "explicit-minus-one-stop",
          "critical": true
        },
        {
          "id": "reverse-clamp-start",
          "critical": true
        },
        {
          "id": "reverse-clamp-stop",
          "critical": true
        },
        {
          "id": "clipped-both-descending",
          "critical": true
        },
        {
          "id": "interior-reverse",
          "critical": false
        },
        {
          "id": "reverse-after-empty",
          "critical": false
        },
        {
          "id": "reverse-stride-then-slice",
          "critical": true
        },
        {
          "id": "double-reverse-nonaligned",
          "critical": true
        },
        {
          "id": "large-precise-decimal",
          "critical": false
        },
        {
          "id": "large-index-range",
          "critical": true
        },
        {
          "id": "huge-range-tiny-tail",
          "critical": true
        }
      ]
    }
  }
};
