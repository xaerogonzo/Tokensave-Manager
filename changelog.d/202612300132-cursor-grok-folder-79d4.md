### Fixed
- (tasks) **Cursor desktop chats are listed again.** Current Cursor builds keep them under `~/.grok/agent-host-daemon`, not `~/.cursor`, so history, handoff and session grounding saw nothing recent. Both folders are read now, and titles and folders come from Cursor's own session record.

### Added
- (tasks) **Recent Cursor chats in the Active sessions view.** Cursor has no per-chat process, so these are the chats written in the last 30 minutes while its agent host is up, and are labelled that way.
