window.ER = {
 "audit_log": {
  "class": "AuditLog",
  "columns": [
   {
    "name": "id",
    "type": "int",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "tenant_id",
    "type": "str(32)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": true,
    "fk": []
   },
   {
    "name": "actor_id",
    "type": "str(32)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "actor_role",
    "type": "str(20)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "action",
    "type": "str(60)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "resource_type",
    "type": "str(40)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "resource_id",
    "type": "str(64)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "subject_user_id",
    "type": "str(32)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "detail",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "ip",
    "type": "str(64)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "status_code",
    "type": "int",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "created_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": []
   }
  ],
  "unique": []
 },
 "catalog_revisions": {
  "class": "CatalogRevision",
  "columns": [
   {
    "name": "id",
    "type": "int",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "entity_type",
    "type": "str(20)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "entity_id",
    "type": "str(60)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": []
   },
   {
    "name": "version",
    "type": "int",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "snapshot",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "changed_by",
    "type": "str(32)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "changed_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": []
 },
 "food_items": {
  "class": "FoodItem",
  "columns": [
   {
    "name": "id",
    "type": "str(60)",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "version",
    "type": "int",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "names",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "category",
    "type": "str(30)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "serving_desc",
    "type": "str(120)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "serving_g",
    "type": "float",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "nutrients",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "allergens",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "tags",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "cost_per_serving",
    "type": "float",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "source",
    "type": "str(200)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "source_ref",
    "type": "str(300)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "status",
    "type": "str(20)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "updated_by",
    "type": "str(32)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "updated_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": []
 },
 "recipes": {
  "class": "Recipe",
  "columns": [
   {
    "name": "id",
    "type": "str(60)",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "version",
    "type": "int",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "name",
    "type": "str(200)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "names",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "meal_types",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "ingredients",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "steps",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "cultural_tags",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "equipment",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "prep_minutes",
    "type": "int",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "status",
    "type": "str(20)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "source",
    "type": "str(200)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "updated_by",
    "type": "str(32)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "updated_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": []
 },
 "tenants": {
  "class": "Tenant",
  "columns": [
   {
    "name": "id",
    "type": "str(32)",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "name",
    "type": "str(200)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "region",
    "type": "str(8)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "created_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": []
 },
 "users": {
  "class": "User",
  "columns": [
   {
    "name": "id",
    "type": "str(32)",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "tenant_id",
    "type": "str(32)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": [
     {
      "table": "tenants",
      "column": "id",
      "ondelete": null
     }
    ]
   },
   {
    "name": "role",
    "type": "str(20)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "display_name",
    "type": "str(200)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "token_hash",
    "type": "str(64)",
    "pk": false,
    "nullable": false,
    "unique": true,
    "index": true,
    "fk": []
   },
   {
    "name": "email",
    "type": "str(254)",
    "pk": false,
    "nullable": true,
    "unique": true,
    "index": true,
    "fk": []
   },
   {
    "name": "password_hash",
    "type": "str(200)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "is_active",
    "type": "bool",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "failed_logins",
    "type": "int",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "locked_until",
    "type": "datetime",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "last_login_at",
    "type": "datetime",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "password_changed_at",
    "type": "datetime",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "created_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": []
 },
 "allergies": {
  "class": "Allergy",
  "columns": [
   {
    "name": "id",
    "type": "int",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "user_id",
    "type": "str(32)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": [
     {
      "table": "users",
      "column": "id",
      "ondelete": "CASCADE"
     }
    ]
   },
   {
    "name": "allergen",
    "type": "str(60)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "kind",
    "type": "str(20)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "severity",
    "type": "str(20)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "source",
    "type": "str(30)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "created_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": []
 },
 "auth_sessions": {
  "class": "AuthSession",
  "columns": [
   {
    "name": "token_hash",
    "type": "str(64)",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "user_id",
    "type": "str(32)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": [
     {
      "table": "users",
      "column": "id",
      "ondelete": "CASCADE"
     }
    ]
   },
   {
    "name": "created_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "expires_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": []
 },
 "care_constraints": {
  "class": "CareConstraint",
  "columns": [
   {
    "name": "id",
    "type": "str(32)",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "user_id",
    "type": "str(32)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": [
     {
      "table": "users",
      "column": "id",
      "ondelete": "CASCADE"
     }
    ]
   },
   {
    "name": "kind",
    "type": "str(30)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "params",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "pathway",
    "type": "str(40)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "source",
    "type": "str(30)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "status",
    "type": "str(20)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "rationale",
    "type": "text",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "created_by",
    "type": "str(32)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "reviewed_by",
    "type": "str(32)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "reviewed_at",
    "type": "datetime",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "effective_from",
    "type": "date",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "effective_to",
    "type": "date",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "version",
    "type": "int",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "supersedes",
    "type": "str(32)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "created_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": []
 },
 "care_team_links": {
  "class": "CareTeamLink",
  "columns": [
   {
    "name": "id",
    "type": "int",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "patient_id",
    "type": "str(32)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": [
     {
      "table": "users",
      "column": "id",
      "ondelete": "CASCADE"
     }
    ]
   },
   {
    "name": "member_id",
    "type": "str(32)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": [
     {
      "table": "users",
      "column": "id",
      "ondelete": "CASCADE"
     }
    ]
   },
   {
    "name": "role",
    "type": "str(20)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "scopes",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "active",
    "type": "bool",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "created_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": [
   [
    "patient_id",
    "member_id"
   ]
  ]
 },
 "consents": {
  "class": "Consent",
  "columns": [
   {
    "name": "id",
    "type": "int",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "user_id",
    "type": "str(32)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": [
     {
      "table": "users",
      "column": "id",
      "ondelete": "CASCADE"
     }
    ]
   },
   {
    "name": "scope",
    "type": "str(40)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "granted",
    "type": "bool",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "notice_version",
    "type": "str(40)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "updated_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": [
   [
    "user_id",
    "scope"
   ]
  ]
 },
 "health_conditions": {
  "class": "HealthCondition",
  "columns": [
   {
    "name": "id",
    "type": "int",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "user_id",
    "type": "str(32)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": [
     {
      "table": "users",
      "column": "id",
      "ondelete": "CASCADE"
     }
    ]
   },
   {
    "name": "code",
    "type": "str(60)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "source",
    "type": "str(30)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "notes",
    "type": "text",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "created_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": []
 },
 "log_entries": {
  "class": "LogEntry",
  "columns": [
   {
    "name": "id",
    "type": "str(32)",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "user_id",
    "type": "str(32)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": [
     {
      "table": "users",
      "column": "id",
      "ondelete": "CASCADE"
     }
    ]
   },
   {
    "name": "kind",
    "type": "str(10)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "logged_for",
    "type": "date",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": []
   },
   {
    "name": "meal_slot",
    "type": "str(20)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "input_method",
    "type": "str(20)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "raw_text",
    "type": "text",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "items",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "nutrients",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "confidence",
    "type": "float",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "needs_confirmation",
    "type": "bool",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "corrected",
    "type": "bool",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "corrections",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "habit_type",
    "type": "str(30)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "habit_value",
    "type": "float",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "plan_id",
    "type": "str(32)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "image_ref",
    "type": "str(300)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "created_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": []
 },
 "meal_feedback": {
  "class": "MealFeedback",
  "columns": [
   {
    "name": "id",
    "type": "int",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "user_id",
    "type": "str(32)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": [
     {
      "table": "users",
      "column": "id",
      "ondelete": "CASCADE"
     }
    ]
   },
   {
    "name": "recipe_id",
    "type": "str(60)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "rating",
    "type": "int",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "reason",
    "type": "str(300)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "created_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": []
 },
 "meal_plans": {
  "class": "MealPlan",
  "columns": [
   {
    "name": "id",
    "type": "str(32)",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "user_id",
    "type": "str(32)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": [
     {
      "table": "users",
      "column": "id",
      "ondelete": "CASCADE"
     }
    ]
   },
   {
    "name": "start_date",
    "type": "date",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "days",
    "type": "int",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "targets",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "plan",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "shopping_list",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "validation",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "rationale",
    "type": "text",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "rationale_source",
    "type": "str(80)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "generated_by",
    "type": "str(120)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "catalog_version",
    "type": "str(64)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "status",
    "type": "str(20)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "created_by",
    "type": "str(32)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "created_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": []
 },
 "profiles": {
  "class": "Profile",
  "columns": [
   {
    "name": "user_id",
    "type": "str(32)",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": [
     {
      "table": "users",
      "column": "id",
      "ondelete": "CASCADE"
     }
    ]
   },
   {
    "name": "locale",
    "type": "str(16)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "age_band",
    "type": "str(16)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "diet_pattern",
    "type": "str(30)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "religious_preferences",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "liked_cuisines",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "disliked_foods",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "excluded_ingredients",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "budget_per_day",
    "type": "float",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "cooking_equipment",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "max_prep_minutes",
    "type": "int",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "meal_slots",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "goals",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "daily_kcal_goal",
    "type": "int",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "hide_calorie_numbers",
    "type": "bool",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "ed_risk_flag",
    "type": "bool",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "retention_days",
    "type": "int",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "updated_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": []
 },
 "progress_exports": {
  "class": "ProgressExport",
  "columns": [
   {
    "name": "id",
    "type": "str(32)",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "user_id",
    "type": "str(32)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": [
     {
      "table": "users",
      "column": "id",
      "ondelete": "CASCADE"
     }
    ]
   },
   {
    "name": "summary",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "shared_with",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "created_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": []
 },
 "reminders": {
  "class": "Reminder",
  "columns": [
   {
    "name": "id",
    "type": "int",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "user_id",
    "type": "str(32)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": [
     {
      "table": "users",
      "column": "id",
      "ondelete": "CASCADE"
     }
    ]
   },
   {
    "name": "kind",
    "type": "str(30)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "time_of_day",
    "type": "str(5)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "weekdays",
    "type": "json",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "message",
    "type": "str(200)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "enabled",
    "type": "bool",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": []
 },
 "safety_events": {
  "class": "SafetyEvent",
  "columns": [
   {
    "name": "id",
    "type": "str(32)",
    "pk": true,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "user_id",
    "type": "str(32)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": true,
    "fk": [
     {
      "table": "users",
      "column": "id",
      "ondelete": "CASCADE"
     }
    ]
   },
   {
    "name": "rule_id",
    "type": "str(20)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "rule_version",
    "type": "str(20)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "category",
    "type": "str(30)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "severity",
    "type": "str(10)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "trigger_source",
    "type": "str(30)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "trigger_excerpt",
    "type": "str(300)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "response",
    "type": "text",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "escalation_path",
    "type": "str(60)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "status",
    "type": "str(20)",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "resolved_by",
    "type": "str(32)",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "resolution_note",
    "type": "text",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "resolved_at",
    "type": "datetime",
    "pk": false,
    "nullable": true,
    "unique": false,
    "index": false,
    "fk": []
   },
   {
    "name": "created_at",
    "type": "datetime",
    "pk": false,
    "nullable": false,
    "unique": false,
    "index": false,
    "fk": []
   }
  ],
  "unique": []
 }
};
