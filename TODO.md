# LangCon TODO

Planned changes for the next LangCon update. Nothing here is implemented yet.

## 1. Make the OpenAI model a single setting (`OPENAI_MODEL`)

**Status:** Not started. Do in the next release; production is live, so no hotfix.
**Raised by:** Saimon (Dec 2026), when moving to the `gpt-6.2-sol` model.

### Problem

The model name `gpt-4o-mini` is hard-coded in three places:

| Where | What it does |
| --- | --- |
| `src/assessments/services/questions.py:19` | `DEFAULT_MODEL`, follow-up question generation (Q1/Q2) |
| `src/assessments/services/evaluation.py:9` | `DEFAULT_MODEL`, final evaluation after the reading step |
| `src/assessments/views.py:106` | `model = "gpt-4o-mini"` inside `llm_test`, the `/test/` connectivity check |

Changing model means editing code and redeploying, and it is easy to miss one place.

Note: both services use the constant as a default argument
(`def generate_followups_from_statement(statement, model=DEFAULT_MODEL)`), so the
value is fixed when the module is imported. The fix must read the setting at call
time, or overriding it in tests and restarting with a new value will not behave as
expected.

### Plan

1. **Setting.** In `src/config/settings.py`, next to the other env-driven settings:

   ```python
   OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
   ```

   The default keeps current behaviour until the variable is set.

2. **Helper.** New `src/assessments/services/config.py`:

   ```python
   from django.conf import settings


   def get_openai_model() -> str:
       return settings.OPENAI_MODEL
   ```

3. **Use it in all three places, at call time.** Remove both `DEFAULT_MODEL`
   constants. Change the signatures to `model: str | None = None` and resolve with
   `model = model or get_openai_model()` inside the function. In `llm_test`, use
   `get_openai_model()` instead of the literal.

4. **Config files.**
   - `.env.example`: add `OPENAI_MODEL=gpt-4o-mini` (placeholder, with a comment).
   - Each machine's `.env`: set `OPENAI_MODEL=gpt-6.2-sol` when ready to switch.

5. **Docs.** Update `AGENTS.md` (section 5, LLM services bullet, which currently says
   "default to `gpt-4o-mini`") to describe `OPENAI_MODEL`.

### Tests (OpenAI mocked, no live calls)

- With no `OPENAI_MODEL` override, both services call the client with `gpt-4o-mini`.
- With `settings.OPENAI_MODEL = "test-model"` (pytest `settings` fixture), both
  services pass `test-model` to the client, and the saved evaluation records
  `llm_model_name == "test-model"`.
- An explicit `model=` argument still wins over the setting.

### Deploy checklist

- [ ] Add `OPENAI_MODEL=gpt-6.2-sol` to the production environment (`.env`, or
      wherever production sets env vars). If it is missing, the app silently keeps
      using `gpt-4o-mini`.
- [ ] Restart the app.
- [ ] Check that a new evaluation's `llm_model_name` (visible in admin) shows the new model.
- [ ] Rollback: set `OPENAI_MODEL=gpt-4o-mini` and restart. No code change needed.

### Before switching production to `gpt-6.2-sol`

- Try it locally first on a few sample assessments: check that the follow-up
  questions still come back as valid JSON and evaluation quality is acceptable.
- Compare cost per assessment against `gpt-4o-mini`.

### Related, out of scope

- `llm_test` (`/test/`) is a "temporary dev/test view" that requires only login,
  so any signed-in user, including students, can trigger a paid API call. Consider
  restricting it to admins or removing it in the same release.
- The quoted proposal said an earlier version had a `get_openai_model()` helper;
  this repository's history has no trace of it (possibly the upstream starter).
