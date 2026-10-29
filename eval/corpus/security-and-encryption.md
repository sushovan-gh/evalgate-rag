# Security and Encryption

Quillnote protects notes in transit and at rest.

## Encryption

All traffic between the apps and the service uses TLS 1.2 or later. Notes and attachments are encrypted at rest with AES-256. Encryption keys are rotated every 90 days.

## End-to-end encrypted notebooks

Pro and Team users can mark a notebook as end-to-end encrypted. Content in such a notebook is encrypted on the device with a key derived from a separate passphrase, so the service cannot read it. End-to-end encrypted notebooks cannot be searched from the web client and cannot be shared through public links. If the passphrase is lost, the content cannot be recovered.

## Two-factor authentication

Two-factor authentication supports authenticator apps and hardware security keys. Team administrators can require two-factor authentication for every member of a workspace.

## Session management

Sessions on the web client expire after 14 days of inactivity. Users can sign out of all devices at once from the Security page in account settings.
