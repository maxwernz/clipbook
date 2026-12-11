# Offline Word editor prototype

Build the editor bundle from this directory with Node.js 22.12 or later.

```sh
npm ci
npm run build
```

Run Clipbook from the source worktree and choose **Baustein bearbeiten …** from a module's menu. The main pane shows the editable pages. **Speichern** writes a new library revision, and **Zurück zur Bibliothek** returns to the module list.

The compiled editor is loaded from a local loopback origin. The origin only serves static editor assets. Clipbook passes Word files and saves back through Qt WebChannel, and the editor's browser profile blocks external requests. An internet connection is needed to install npm dependencies the first time.

This bundle uses SuperDoc 2.38.0 for the source-worktree prototype. The standard Clipbook installer does not include it. Verify [SuperDoc licensing](https://docs.superdoc.dev/resources/license/) and check representative documents against Word before packaging the editor for distribution.
