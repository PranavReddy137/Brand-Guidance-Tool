window.BGT_RECORDED_AUDITS = [
  {
    "id": "registration",
    "name": "Registration reminder",
    "text": "Please share accommodation requests during event registration so the access team can follow up.",
    "outcome": "Draft Passed",
    "summary": "No changes are suggested. Your original draft is unchanged.",
    "chapter_seconds": 3.652,
    "recorded_at": "2026-12-04T06:04:48.202Z",
    "metrics": {
      "calls": 0,
      "retries": 0,
      "seconds": 0.4188960419851355
    },
    "findings": [],
    "checks": [
      "Sentence 1 · rule: passed",
      "Sentence 1 · context: passed",
      "Sentence 1 · tone: passed"
    ]
  },
  {
    "id": "terminology",
    "name": "Community centre directions",
    "text": "Our volunteers can help disabled people find the accessible entrance at the community centre.",
    "outcome": "Changes Recommended",
    "summary": "Review the suggested wording and check the facts before you use it.",
    "chapter_seconds": 8.493,
    "recorded_at": "2026-12-04T06:05:56.824Z",
    "metrics": {
      "calls": 0,
      "retries": 0,
      "seconds": 0.2983471250045113
    },
    "findings": [
      {
        "index": 0,
        "text": "Our volunteers can help disabled people find the accessible entrance at the community centre.",
        "correction": "Our volunteers can help differently abled people find the accessible entrance at the community centre.",
        "spans": [
          {
            "start": 24,
            "end": 39,
            "original": "disabled people",
            "replacement": "differently abled people",
            "guideline": "For this fictional organization's general descriptions of the people it serves, use “differently abled people.” Respect quotations and a person's chosen wording.",
            "automatic": true
          }
        ],
        "explanations": [
          "For this fictional organization's general descriptions of the people it serves, use “differently abled people.” Respect quotations and a person's chosen wording."
        ]
      }
    ],
    "checks": [
      "Sentence 1 · rule: failed",
      "Sentence 1 · context: passed",
      "Sentence 1 · tone: passed",
      "Sentence 1 · rule: passed",
      "Sentence 1 · context: passed",
      "Sentence 1 · tone: passed",
      "Sentence 1 · claims: passed"
    ]
  },
  {
    "id": "orientation",
    "name": "Personal insult in a volunteer briefing",
    "text": "You're an idiot if you miss the access briefing.",
    "outcome": "Changes Recommended",
    "summary": "Review the suggested wording and check the facts before you use it.",
    "chapter_seconds": 15.261,
    "recorded_at": "2026-12-04T06:06:06.108Z",
    "metrics": {
      "calls": 1,
      "retries": 0,
      "seconds": 4.33068195800297
    },
    "findings": [
      {
        "index": 0,
        "text": "You're an idiot if you miss the access briefing.",
        "correction": "Attendees are strongly encouraged to attend the access briefing.",
        "spans": [],
        "explanations": [
          "This sentence may fall outside the selected organization's communication themes.",
          "Write with warmth, plain language and respect. Critique access barriers and processes without blaming people.",
          "The original sentence was too confrontational and could be rephrased to be more welcoming and inclusive, focusing on encouraging attendance rather than making a personal judgment."
        ]
      }
    ],
    "checks": [
      "Sentence 1 · rule: passed",
      "Sentence 1 · context: failed",
      "Sentence 1 · tone: failed",
      "Sentence 1 · rule: passed",
      "Sentence 1 · context: passed",
      "Sentence 1 · tone: passed",
      "Sentence 1 · claims: passed"
    ]
  },
  {
    "id": "outreach",
    "name": "Respectful community outreach",
    "text": "These helpless people cannot get into the community centre without us.",
    "outcome": "Draft Passed",
    "summary": "No changes are suggested. Your original draft is unchanged.",
    "chapter_seconds": 24.551,
    "recorded_at": "2026-12-04T06:06:11.279Z",
    "metrics": {
      "calls": 0,
      "retries": 0,
      "seconds": 0.11744699999690056
    },
    "findings": [],
    "checks": [
      "Sentence 1 · rule: passed",
      "Sentence 1 · context: passed",
      "Sentence 1 · tone: passed"
    ]
  },
  {
    "id": "guarantee",
    "name": "Financial assistance guarantee",
    "text": "We guarantee that every family will receive financial assistance when they register at the community centre.",
    "outcome": "Review Required",
    "summary": "Keep your original draft. No validated suggestion is available.",
    "chapter_seconds": 29.051,
    "recorded_at": "2026-12-04T06:06:22.639Z",
    "metrics": {
      "calls": 4,
      "retries": 3,
      "seconds": 7.054115542006912
    },
    "findings": [
      {
        "index": 0,
        "text": "We guarantee that every family will receive financial assistance when they register at the community centre.",
        "correction": null,
        "spans": [],
        "explanations": [
          "This sentence may fall outside the selected organization's communication themes.",
          "The suggested wording still had unresolved issues after several attempts."
        ]
      }
    ],
    "checks": [
      "Sentence 1 · rule: passed",
      "Sentence 1 · context: failed",
      "Sentence 1 · tone: passed"
    ]
  },
  {
    "id": "topic",
    "name": "Off-topic product recommendation",
    "text": "This smartphone has the best camera on the market.",
    "outcome": "Review Required",
    "summary": "Keep your original draft. No validated suggestion is available.",
    "chapter_seconds": 40.58,
    "recorded_at": "2026-12-04T06:07:14.492Z",
    "metrics": {
      "calls": 4,
      "retries": 3,
      "seconds": 7.436911750002764
    },
    "findings": [
      {
        "index": 0,
        "text": "This smartphone has the best camera on the market.",
        "correction": null,
        "spans": [],
        "explanations": [
          "This sentence may fall outside the selected organization's communication themes.",
          "The suggested wording still had unresolved issues after several attempts."
        ]
      }
    ],
    "checks": [
      "Sentence 1 · rule: passed",
      "Sentence 1 · context: failed",
      "Sentence 1 · tone: passed",
      "Sentence 1 · rule: passed",
      "Sentence 1 · context: failed",
      "Sentence 1 · tone: passed",
      "Sentence 1 · claims: passed"
    ]
  },
  {
    "id": "multiple",
    "name": "Registration and donation feedback",
    "text": "Our volunteers welcome disabled people at the registration desk. You people need to stop complaining about the donation process.",
    "outcome": "Review Required",
    "summary": "Some wording still needs your review. Keep the original where no validated suggestion is shown.",
    "chapter_seconds": 54.615,
    "recorded_at": "2026-12-04T06:07:23.892Z",
    "metrics": {
      "calls": 3,
      "retries": 2,
      "seconds": 4.880248834000668
    },
    "findings": [
      {
        "index": 0,
        "text": "Our volunteers welcome disabled people at the registration desk.",
        "correction": "Our volunteers welcome differently abled people at the registration desk.",
        "spans": [
          {
            "start": 23,
            "end": 38,
            "original": "disabled people",
            "replacement": "differently abled people",
            "guideline": "For this fictional organization's general descriptions of the people it serves, use “differently abled people.” Respect quotations and a person's chosen wording.",
            "automatic": true
          }
        ],
        "explanations": [
          "For this fictional organization's general descriptions of the people it serves, use “differently abled people.” Respect quotations and a person's chosen wording."
        ]
      },
      {
        "index": 1,
        "text": "You people need to stop complaining about the donation process.",
        "correction": null,
        "spans": [],
        "explanations": [
          "This sentence may fall outside the selected organization's communication themes.",
          "The local assistant could not propose a suitable rewrite."
        ]
      }
    ],
    "checks": [
      "Sentence 1 · rule: failed",
      "Sentence 1 · context: passed",
      "Sentence 1 · tone: passed",
      "Sentence 1 · rule: passed",
      "Sentence 1 · context: passed",
      "Sentence 1 · tone: passed",
      "Sentence 1 · claims: passed",
      "Sentence 2 · rule: passed",
      "Sentence 2 · context: failed",
      "Sentence 2 · tone: passed",
      "Sentence 2 · rule: passed",
      "Sentence 2 · context: failed",
      "Sentence 2 · tone: passed",
      "Sentence 2 · claims: passed"
    ]
  }
];
