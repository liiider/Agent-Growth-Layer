export default {
  title: 'Local shared folder',
  owner: 'Workspace owner',
  reader: 'Read only',
  intro: 'Add your own document, then invite someone to read it.',
  readerIntro:
    'Open a file to read the current text. Refresh to see new files.',
  files: 'Shared files',
  empty: 'No files yet. Choose a document or paste some text above.',
  readerEmpty: 'No files have been shared yet.',
  add: 'Drop a document here',
  formats: 'Word (.docx), text PDF, CSV, Markdown or TXT · Up to 5 MB',
  previewHelp:
    'Review the extracted text before publishing. Images and scans are skipped.',
  choose: 'Choose file',
  paste: 'Paste text',
  pasteHere: 'Paste the text you want to share.',
  single: 'Choose one document at a time.',
  name: 'Shared filename',
  example: 'Returns policy.txt',
  invalidName: 'Use a shorter filename without a folder path.',
  preview: 'Review before publishing',
  body: 'Text to share',
  audience: 'Who can read this?',
  readers: 'You and these readers can open the file now — {{names}}.',
  onlyMe: 'Only you have access so far. Invite a reader after publishing.',
  future: 'Future readers of this folder will also see this file.',
  cancel: 'Cancel',
  publish: 'Publish to folder',
  edit: 'Edit text',
  reviewUpdate: 'Review the new version',
  update: 'Publish new version',
  updated: 'Updated {{name}}. Readers can reopen the file to see the new text.',
  unchanged: '{{name}} already has this text.',
  before: 'Current shared text',
  stale:
    'This file changed while you were editing. Compare your draft with the current text before publishing.',
  saveAs: 'Will be saved as {{name}}',
  manage: 'Manage readers',
  active: 'Readers with access ({{count}})',
  noReaders: 'Only you have access.',
  pending: 'Pending invitations ({{count}})',
  reinvite: 'New link',
  revoke: 'Revoke access',
  revokeHelp:
    'End this reader’s sign-in and cancel pending links. They will lose access to the folder. Copies already saved remain with them.',
  cancelInvite: 'Cancel invitation',
  cancelHelp:
    'The unused link will stop working. This leaves any existing access unchanged.',
  confirmRemoval: 'Confirm',
  backToList: 'Back to readers',
  cancelled: 'Cancelled the invitation for {{name}}.',
  revoked: 'Revoked access for {{name}}.',
  remember: 'Remember this browser for 7 days',
  personalDevice:
    'Use only on your own device. Bookmark this page after signing in. Signing out forgets this browser.',
  where: 'Where will they open the link?',
  thisComputer: 'This computer',
  anotherDevice: 'Another device',
  address: 'Reader HTTPS address',
  siteHelp:
    'Only use an HTTPS address you control that already forwards to this Studio. Use the root URL without a path.',
  siteGuide: 'How can I connect another device?',
  proxy:
    'Point a trusted HTTPS proxy at 127.0.0.1:8767 and preserve the Host header. If both devices already share a Tailscale network, run this on the host computer.',
  tailscale:
    'Use the HTTPS address it prints. Keep the command running while sharing. You can turn off reader access here under Manage readers.',
  enableInvite: 'Enable address and create invitation',
  invalidSite: 'Enter the HTTPS root address of this workspace.',
  remoteCreated:
    'Send this link privately to {{name}}. They have {{minutes}} minutes to open it from a device that can reach your HTTPS address.',
  stopSite: 'Disable address',
  stopSiteHelp:
    'This signs readers out on other devices and cancels invitations for this address. Local access stays available. Stop your network proxy separately.',
  siteOff: 'The HTTPS reader address is disabled.',
  exists:
    'This file exists. Compare the current text before updating it, or rename your draft to keep both.',
  changed:
    'The list of readers changed. Review who can read this, then publish again.',
  published: 'Saved {{name}} in your local OpenViking workspace.',
  shareNext: 'Invite a reader',
  invite: 'Invite reader',
  inviteHelp:
    'Choose a separate OpenViking username for the person you want to invite.',
  user: 'Reader username',
  badName:
    'Use a different name with 1–48 letters, numbers, underscores or hyphens. Start with a letter, number or underscore.',
  readAccess:
    'Readers can see every file in this folder, including future additions. They cannot change files or invite others.',
  create: 'Create invitation',
  created:
    'For {{name}} only. Open in a separate browser or private window on this computer within {{minutes}} minutes.',
  link: 'Single-use sign-in link',
  privacy:
    'Anyone with this link can sign in once. Reissuing it cancels the previous invitation. Accepting a new invitation replaces that reader’s previous session.',
  manual: 'Select the link and copy it manually.',
  copy: 'Copy link',
  copied: 'Copied',
  invited: 'Read a shared folder',
  accept: 'Accept and sign in',
  separate:
    'Another account is signed in here. Open the invitation in a different browser or a private window to keep the two accounts separate.',
  back: 'Return to my folder',
  signIn: 'Open the local workspace',
  reopen:
    'Owners can run Start again from the local package. Readers can use a new invitation from the owner.',
  expired: 'Your sign-in has expired.',
  badInvite:
    'This invitation has expired or was already used. Ask the owner for a new one.',
}
