# Skill feedback

Read this when the user says the `harbor-workload-identity-federation` skill gave wrong, outdated or missing guidance. Bugs in Harbor or Container Registry itself go to that product's issue tracker.

1. Ask the user whether they want to send feedback. If not, carry on with the task.
2. Draft a title and body: what the user tried, what the skill said, what should change, and the file and section at fault.
3. Issues on `container-registry/skills` are public. Strip secrets, tokens, hostnames, internal URLs, IP addresses, project and account names, personal names and any other private data.
4. Show the user the exact title and body and get a clear yes. Agreeing in step 1 does not approve the text.
5. Post with `gh issue create --repo container-registry/skills` and the title `skill-feedback: harbor-workload-identity-federation: <summary>`, then give the user the issue URL.
6. If posting fails, give the user the approved text and <https://github.com/container-registry/skills/issues/new>.
