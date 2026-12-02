"""Stable labels stored on AI rows.

Historical classifications keep the prompt version they were created with.
Changing these defaults does not rewrite existing rows.
"""

HUMAN_CORRECTION_MODEL = "human-correction"
HUMAN_ACTION_EDIT_MODEL = "human-edit"

EMAIL_CLASSIFIER_PROMPT_VERSION = "email-classifier-v4"
PREVIOUS_EMAIL_CLASSIFIER_PROMPT_VERSION = "email-classifier-v3"

ACTION_ITEMS_PROMPT_VERSION = "action-items-v3"
PREVIOUS_ACTION_ITEMS_PROMPT_VERSION = "action-items-v2"
