# LangCon TODO

Open work only. Delete an item when it is done; Git keeps the history.
Last updated: 22 December 2026.

## 1. Before 14 January 2027: move off `gpt-4o-mini` and deploy

OpenAI shuts down `gpt-4o-mini` on **14 January 2027**
([deprecations](https://developers.openai.com/api/docs/deprecations)). Production used it
when this was written. After that date, a student who submits their writing would have it
locked without follow-up questions, and AI evaluations would fail. Neither is retried.

- [ ] Change the fallback from `gpt-4o-mini` to `gpt-6-luna` (OpenAI's named replacement) in
      `src/config/settings.py`, `.env.example`, `README.md` and `AGENTS.md`.
- [ ] Test `gpt-6-luna` and `gpt-6.2-sol` on sample assessments. Follow-up questions must
      come back as valid JSON. Compare evaluation quality, speed and cost. Students wait on
      the page during these calls, so check server timeouts too.
- [ ] Choose the production model with Saimon.
- [ ] Deploy (checklist below).

Standard prices per 1M tokens on 22 December 2026 ([pricing](https://developers.openai.com/api/docs/pricing)):

| Model | Input | Output |
| --- | --- | --- |
| `gpt-4o-mini` | $0.15 | $0.60 |
| `gpt-6-luna` | $0.10 | $0.50 |
| `gpt-6.2-sol` | $2.00 | $10.00 |

The admin-only `/test/` view sends `max_tokens=6`. Newer reasoning models may reject that or
return an empty reply, so an error there does not prove that assessments are broken.

### Waiting to be deployed

Check the commit running in production first; earlier work on `main` may also be waiting.

- `b3d4152`: the word-count warning shows each step's real limits. A student reported 250–300
  on follow-up question 2, where the limit is 100–150.
- `40fc23a`: the OpenAI model is one setting, `OPENAI_MODEL`.
- `ee43961`: the `/test/` OpenAI check is admin-only.

### Deploy checklist

- [ ] Back up the database and note the current commit.
- [ ] Pull the latest `main` and install any changed requirements.
- [ ] Set `OPENAI_MODEL` in the production `.env` to the chosen model.
- [ ] `python src/manage.py migrate`
- [ ] `npm run tw:build`, then `python src/manage.py collectstatic --noinput`
- [ ] Restart the app.
- [ ] With a test student, check that the follow-up question 2 warning says 100–150, then
      finish the assessment and check the model name saved on its evaluation in admin.
- [ ] To roll back the model, set `OPENAI_MODEL` to another tested model and restart.
