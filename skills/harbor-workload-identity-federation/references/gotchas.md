# Gotchas

- `iss` and `aud` belong to the trusted issuer, never to claim rules (400). The audience cannot change once set.
- On GitHub, match `repository_id` or `repository` plus `ref`, not `sub`. See [github-actions.md](github-actions.md).
- Harbor allows 60 seconds of clock skew. GitHub tokens expire five minutes after minting.
- 2.16 and newer set the gate with `PUT /api/v2.0/features/{key}`; 2.15 uses `/configurations`. Other version boundaries: [harbor-setup.md](harbor-setup.md).
- A `level: project` robot also needs `enable_project_federated_robot_accounts`, even with a system trusted issuer.
- Give the robot the narrowest permissions and rules. A push robot needs tighter rules than a pull robot.
