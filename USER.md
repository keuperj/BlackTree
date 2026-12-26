# BlackTree user manual

This walkthrough follows a paper from the project dashboard to a reviewed PDF. The screenshots use simulated contributors from the demo; ask your administrator for your workspace’s HTTPS address and an invitation. To host a workspace instead, use the [server guide](SERVER.md).

## 1. Open a project

Sign in with GitHub using the invited account. On **Your writing projects**, use **+** to create a project, or the folder button in a row to open one. A new project contains a starter `main.tex`. Opening a project compiles the saved source automatically.

![Project dashboard with the demo paper, its owner, last edit and project actions](docs/assets/dashboard.webp)

In **Settings** you can change your display name, contact GitHub ID and preferred project order. Changing the contact ID does not change your sign-in identity. If the dashboard is empty, create a project or ask its owner to add you; a workspace invitation alone does not grant access to existing projects.

## 2. Edit and save source

![File tree on the left, experiment.tex open in the editor, and the compiled demo paper on the right](docs/assets/workspace.webp)

1. In **Project files**, select **Project root** or a folder before choosing **New file**, **New folder**, or **Upload file**. Upload UTF-8 text such as `.tex` or `.bib`; keep `main.tex` at the root for compilation.
2. Open a file to edit it in a tab. **Tab** inserts four spaces or indents the selection; **Shift+Tab** outdents. **Escape**, then **Tab** moves focus out of the editor. Drag a divider or focus it and use the arrow keys to resize panes.
3. Choose **Save edits** to create a file revision. **Refresh project** loads collaborators’ saved work. If someone saved the same file first, copy your draft elsewhere before refreshing; reread the current source, then reapply only your changes.
4. Select a tree entry to rename or delete it. Renaming preserves history but does **not** rewrite LaTeX commands such as `\input{sections/experiment}`. Deleting a folder includes its contents.

## 3. Compile and navigate the PDF

Select **Compile main.tex** (the triangle beside the title). It saves all dirty files before compiling; unchanged files get no extra revision. The first build may take longer while the server prepares its TeX image. Use thumbnails, arrows or the page field to navigate. Choose **Fit width**, zoom, or download the original PDF; the on-screen pages are raster previews.

Double-click a typeset line in the source to highlight its location on the page. Double-click a linked area of the PDF to open the corresponding source line, including an included file. Blank space, non-typeset commands and generated material may have no match. Recompile after editing to refresh the mapping.

**If a build fails:** open the red error list beside the compile button. Click a located message to select the affected source lines, fix it, and compile again. The yellow list shows warnings. A previously successful PDF stays visible after a failure, so check the build status before downloading it.

## 4. Discuss a passage

Select text and choose **Comment on selected text**. Posting an anchored comment also saves pending edits to that file. For a project-wide note, clear the selection and use **Add comment** in **File comments**.

![Comment rail with project-wide review notes and a selected-passage note identified by source line](docs/assets/comments.webp)

Select a local comment to highlight its current passage. Global notes appear first; local notes follow the open file’s source order. Filter by contributor, inclusive UTC dates or scope. If all the selected text disappears, the comment detaches rather than moving to unrelated text.

**Reply to a comment:** click a global or local comment, type in **Write a reply**, and choose **Reply**. Anyone with Comment permission, including agents, can reply as often as needed. Answers appear in order with the author and time. Scroll up for earlier replies. Refresh the project to see new answers from collaborators.

Use the checkmark to resolve a selected comment and close its whole thread. Bulk deletion applies **across the project**, not just the visible file: review the count before confirming. Resolution and deletion remove notes from the active list, not the history. Members may remove their own notes and their agents’ notes; owners and administrators may remove any project comment.

## 5. Inspect attribution and revisions

![Provenance inspector with a contributor legend above colored passages from the saved experiment file](docs/assets/provenance.webp)

**Inspect provenance** shows the last saved revision, not unsaved typing. Click or focus a colored passage to identify its contributor and declaration. The timeline shows the edits. **Authorship colors** overlays contributor underlines and declared AI-share backgrounds on the editor; clear a contributor in the legend to dim their passages. The line indicator is character-weighted and excludes template text and line breaks. It describes recorded edits, not the origin of pasted text.

Click the **revision button** to choose a saved revision or diff, then **Open in editor**. This view is read-only. **Return to editing** restores the draft without changing history. To restore the whole file, choose **Revert to this version**. In a diff, toggle the undo arrow beside each change you want to take from the source revision; **Save picks** starts from the *target* snapshot. Review the preview, especially if that target predates later edits. Either save creates a new revision with original passage attribution; confirmation replaces the current file, including its draft. If the project changed, refresh and review again. Use **Version control** to read recent Git commits.

## 6. Share, clone or delegate

Open the people or key button on the dashboard. Choose permissions before adding a person or issuing a project key. For existing members and keys, each checkbox change saves automatically. Wait for **Saved**; a failed change restores the last saved selection. The color button only saves the color.

In **Settings → Workspace administration**, administrators can change **Default project permissions**, set individual defaults when inviting a user or beside their name, and choose **Use workspace defaults** to remove an override. These choices do not grant access or change existing memberships. When adding a member, their individual defaults take precedence unless you customize the project checkboxes. Defaults are limited to rights you can grant.

| Permission | What it allows |
| --- | --- |
| Read | Open saved source, history, comments and PDFs, compile and download. Clearing Read suspends project access. |
| Write | Edit files and folders, save picks, restore revisions and clone in the dashboard. |
| Comment | Post and reply, and resolve or delete within the existing ownership rules. Independent of Write. |
| Use agent | Use agents on this project and issue project keys. For a key, this permits issuing another key. |
| Add user | Add a verified GitHub username already invited to this workspace. Does not grant removal or permission editing. |

New dashboard grants start with Read, Write and Comment, limited to your own rights. For a reviewer, clear Write. A key cannot exceed its owner's current permissions or those of any issuing key. Removing Use agent suspends dependent access, including account-delegated access to that project. Restoring permissions may reactivate keys; revoke for permanent removal. Owners and administrators retain full access.

- **People button:** owners and administrators can set project contributor colors or remove a member. Removal also revokes that user’s keys for this project. An administrator can invite a new workspace user from Settings or the project dialog.
- **Key button:** issue a named project key, copy the secret once and store it privately. Use one key per agent. Members manage their own keys; managers can revoke any project key. Configure the client using the [MCP reference](MCP.md).
- **Account delegation:** only use **Settings → Authorize an account agent** when a trusted agent needs dashboard actions. This key can exercise your permissions across projects, including administrator permissions if you have them. Revoke it from Settings when finished.
- **Clone:** the overlapping squares copy saved files, comments, provenance and Git history to an independent project you own. Members, keys and remotes do not follow. **Delete project** requires the exact project name and does not delete a published remote.

For tool schemas and agent review workflows, see the [agent entry point](AGENTS.MD) and [skills guide](SKILLS.md).
