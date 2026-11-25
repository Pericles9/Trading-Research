# Icons

Every `name.svg` in this folder is an icon called `name`. The page reads the folder once at start (`/api/icons`, see `iconset.py`), so a file you add or replace shows on the next reload: no restart, no code change.

- **Where a control uses an icon and the file is missing or unusable, the control shows its old text instead.** Nothing ever shows blank. To go back to text for one control, delete (or rename) its file.
- Icons are drawn in the colour of the text around them, so use `stroke="currentColor"` / `fill="currentColor"` (or leave fills off and the page draws them as 2-px outlines). A file needs a `viewBox` (default `0 0 24 24`), a single `<svg>`, no scripts or event handlers (those files are refused), and under 20 kB.
- File names are lower-case letters, digits and `-`. The names the code uses are the ones present here; `go` is the "jump to time" arrow, `docs` the "Docs ?" book, `float` the float/dock button, and so on.
- To use an icon on a new control: in JavaScript `iconBtn(button, 'name', 'Words')` (words become the tooltip and the accessible name; with no file they stay as the label), or in static HTML `data-icon="name"` on the element.

The drawings are from [Lucide](https://lucide.dev) (ISC licence, `LICENSE-lucide.txt`), renamed to this app's names; `star-fill.svg` is Lucide's star with a fill.
