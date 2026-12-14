# Skill feedback

Read this when the user says the `harbor-workload-identity-federation` skill gave wrong or outdated guidance, lacks something, or could be better. It covers feedback on the skill text. Problems with Harbor or Container Registry itself go to the product's own issue tracker.

GitHub issues on `container-registry/skills` are public. Post nothing until the user has read the exact title and body and said yes.

## Leave out

The draft comes from the conversation, so remove these first and describe the problem in general terms:

- passwords, robot account secrets, tokens, and CLI secrets
- registry hostnames, internal URLs, and IP addresses
- project, repository, and robot account names that identify the user's organisation
- names, email addresses, and other personal data
- private code, configuration, and logs

## Steps

1. Ask the user whether they want to send feedback to the skill maintainers. If they decline, carry on with the task.
2. Draft the issue from the table below. Name the file and section that caused the problem.
3. Show the user the exact title and body and ask a yes or no question, such as "Post this as a public issue on container-registry/skills?". Agreeing in step 1 does not approve the text. If they ask for changes, apply them and ask again. If they say no, do not post.
4. Create the issue with the approved text, for example with `gh issue create --repo container-registry/skills`. Use the title format `skill-feedback: harbor-workload-identity-federation: <summary of the problem>`.
5. Give the user the issue URL. If posting fails, give them the approved title and body and this link to file it by hand: <https://github.com/container-registry/skills/issues/new>

## Issue body

| Field | Value |
|-------|-------|
| Type | `bug` (incorrect guidance), `outdated`, `missing`, or `improvement` |
| Skill | `harbor-workload-identity-federation` |
| Source | File and section, such as `SKILL.md` > "Gotchas" or `references/<file>.md` > "<section>" |
| Agent | The agent and model in use, if known |
| Harbor version | The version of the instance, if known |
| Task | What the user was trying to do |
| Expected | What should have happened |
| Actual | What the skill said, or what happened |
| Suggested fix | How the skill should change. Leave blank if unsure |
