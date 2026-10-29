# Sync and Offline Mode

Quillnote keeps notes synchronised across the desktop, mobile and web clients.

## How sync works

Changes are uploaded in the background within five seconds of the last keystroke. Each edit is recorded as an operation, and operations from different devices are merged with a conflict-free replicated data type, so two people editing different paragraphs never overwrite each other.

## Conflict copies

When the same paragraph is edited on two devices while both are offline, Quillnote keeps the version that synced first and saves the other version as a conflict copy. Conflict copies appear in the notebook with the suffix (conflict) and are deleted automatically after 30 days.

## Offline mode

The desktop and mobile apps work fully offline. By default the mobile app stores the 500 most recently opened notes for offline use; the desktop app stores every note. Attachments larger than 25 MB are not downloaded for offline use on mobile unless the note is pinned.

## Sync status

A green dot in the status bar means everything is synced. An amber dot means changes are waiting to upload, and a red dot means sync has failed and needs attention.
