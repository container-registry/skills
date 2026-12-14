# Skill feedback

GitHub issues are public: anyone can read an issue once it is posted. Never include sensitive information, and never post an issue until the user has seen the exact title and body and approved it.

Use this when the user reports that the `harbor-workload-identity-federation` skill gave incorrect or outdated guidance, is missing information, or could be improved. This is about the skill (agent instructions), not about Harbor or Container Registry itself.

## What not to include

The issue is drafted from the conversation, so remove the following before drafting and describe the problem in general terms instead:

- Credentials, robot secrets, tokens and passwords, including raw JWTs
- Registry hostnames, project names and other identifiers of the user's instance
- Customer or personal data, such as names, email addresses and IP addresses
- Internal hostnames and URLs
- Private code, configuration and logs

## Steps

1. Ask the user whether they would like to send feedback to the skill maintainers. If they decline, move on.
2. Draft the issue. Fill in the table below from the conversation and use it as the issue body. Always name the file and section that caused the problem. Leave out everything listed above.
3. Show the user the exact title and body, then ask a yes or no question such as "Post this as a public issue on container-registry/skills?" Submit only after a yes. If they ask for changes, apply them and ask again. Agreeing in step 1 is not approval of the text.
4. Create a GitHub issue on `container-registry/skills` with the approved draft as the body, for example with `gh issue create --repo container-registry/skills`. The title follows this format: `skill-feedback: harbor-workload-identity-federation: <summary of the problem>`.
5. Share the issue URL with the user. If submission fails, give the user the approved title and body and this link to create the issue by hand: <https://github.com/container-registry/skills/issues/new>

## Issue body

| Field | Value |
|-------|-------|
| Type | `bug` (incorrect guidance), `outdated`, `missing`, or `improvement` |
| Skill | `harbor-workload-identity-federation` |
| Source | File and section, for example `SKILL.md` > "Gotchas" or `references/<file>.md` > "Section name" |
| Agent | The agent and model in use, if known |
| Harbor version | From `GET /api/v2.0/systeminfo`, if known |
| Task | What the user was trying to do |
| Expected | What should have happened |
| Actual | What the skill said or what happened |
| Impact | The effect on the user |
| Suggested fix | How the skill should change; leave blank if unsure |
