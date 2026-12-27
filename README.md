[![PyPI Version](https://img.shields.io/pypi/v/unclutter-directory)](https://pypi.org/project/unclutter-directory/)
[![Python Versions](https://img.shields.io/pypi/pyversions/unclutter-directory)](https://pypi.org/project/unclutter-directory/)
[![Tests](https://github.com/zirition/unclutter-directory/workflows/Python%20package/badge.svg)](https://github.com/zirition/unclutter-directory/actions?query=workflow%3APython%20package)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](https://opensource.org/licenses/MIT)

# Unclutter Directory

Use YAML rules to move, compress or delete files and whole folders. You can also
find extracted folders that match their archives and remove redundant copies.

- [Sort files by name and size](#quick-start)
- [Move inactive project folders](#move-inactive-project-folders)
- [Write rules](#how-rules-work)
- [Search inside archives](#search-inside-archives)
- [Find unpacked copies](#find-unpacked-copies)

## Quick start

Install with Python 3.11 or later.

```bash
python -m pip install unclutter-directory
```

Save the following as `rules.yaml`. It moves PDFs smaller than 50 MB from
`~/Downloads` to `~/Downloads/documents/` when you run the commands below.

```yaml
- name: Sort small PDFs
  conditions:
    end: ".pdf"
    smaller: "50MB"
  action:
    type: move
    target: "documents/"
```

Check the rules and preview the matching items before changing anything.

```bash
unclutter-directory validate rules.yaml
unclutter-directory organize ~/Downloads rules.yaml --dry-run
```

If the preview looks right, apply the rule.

```bash
unclutter-directory organize ~/Downloads rules.yaml
```

You can omit the rules argument if you save the file as
`.unclutter_rules.yaml` in the directory being organized. You can also run
`python -m unclutter_directory` in place of `unclutter-directory`.

## Move inactive project folders

Suppose you want to move a project only when **every file in it has gone at
least 180 days without modification**. Save this as `inactive.yaml` and
replace `/Volumes/Backup/Projects/` with your own absolute destination path.

```yaml
- name: Move inactive projects
  is_directory: true
  conditions:
    older: "180d"
  action:
    type: move
    target: "/Volumes/Backup/Projects/"
```

Point the command at the **parent** of the projects you want to check.

```bash
unclutter-directory organize ~/Projects inactive.yaml --dry-run
```

| Contents of `~/Projects` | Result when applied |
| --- | --- |
| `Atlas/` contains only files last modified a year ago | Moves the entire folder to `/Volumes/Backup/Projects/Atlas/` |
| `Beacon/` contains old files and `notes/todo.txt` edited yesterday | Leaves all of `Beacon/` in place |
| `summary.txt` was last modified a year ago | Skips it because the rule selects directories |

Remove `--dry-run` to move the selected folders.
Keep the destination outside the scanned directory so it won't become a
candidate on the next run. A move removes the source from its original location.

### How directory age and size are calculated

- **Age** uses the most recent file modification time anywhere in the folder,
  including nested folders. If there are no files, the folder's own modification
  time is used. Reading a file alone does not reset its age.
- **Size** adds up the sizes of all files in the folder tree. Adding
  `larger: "1GB"` alongside `older` selects only inactive folders over 1 GB.
- **Scope** is one immediate child at a time. Nested files contribute to the
  calculation, including hidden files, but do not get separate actions.

Time filters use elapsed durations. Access times, fixed calendar dates and
a shared storage budget such as “keep the newest 2.5 GB” are unsupported.

## How rules work

A rules file is a nonempty YAML list. Each rule needs at least one
`conditions` entry and one `action`. Optional `name` and `description` fields
can explain its purpose. Unknown rule and action fields are rejected. Each run
uses the rules it validated, even if the YAML file changes during processing.

1. `organize` considers the immediate children of the supplied directory.
   Names starting with a dot are skipped unless you pass `--include-hidden`.
2. Rules select files by default. Set `is_directory: true` to select folders
   only. Name conditions then apply to the folder's own name.
3. **All conditions in a rule must match. The first matching rule wins.**
   Put specific rules before broader ones. Unmatched items stay in place.

### Conditions

| Key | Test | Example |
| --- | --- | --- |
| `start` | Name starts with | `start: "report_"` |
| `end` | Name ends with | `end: ".pdf"` |
| `contain` | Name contains | `contain: "draft"` |
| `regex` | Regular expression matches from the start of the name | `regex: '^report_\d+\.pdf$'` |
| `larger` | Size is strictly greater than | `larger: "100MB"` |
| `smaller` | Size is strictly less than | `smaller: "2GB"` |
| `older` | Age is at least the duration | `older: "30d"` |
| `newer` | Age is at most the duration | `newer: "2w"` |

Name matching ignores case by default. Set `case_sensitive: true` on a rule
to preserve case. Use single quotes around YAML regexes to preserve backslashes.

- Size units are `B`, `KB`, `MB` and `GB` in multiples of 1024. The default is bytes.
- Time units are `s`, `m`, `h`, `d` and `w`. The default is seconds.
  **Both `m` and `M` mean minutes.** Use `180d` for roughly six months.

### Actions and destinations

| `action.type` | Effect | `action.target` |
| --- | --- | --- |
| `move` | Relocates the selected item with its contents | Required |
| `compress` | Creates a ZIP and removes the original after successful compression | Required |
| `delete` | Permanently removes the file or entire directory tree | Omit |

Relative targets resolve from the directory passed to `organize`. Use an
absolute path for destinations outside it because validation rejects `..`. Missing
destination directories are created automatically. If a destination name
already exists, the tool adds a suffix such as `_1`.

For example, this rule replaces large, inactive project folders with ZIP files.

```yaml
- name: Compress old projects
  is_directory: true
  conditions:
    older: "180d"
    larger: "100MB"
  action:
    type: compress
    target: "/Volumes/Backup/ProjectArchives/"
```

Compression rejects symbolic links and special files, including entries inside
a selected folder. If any entry cannot be archived, the source is preserved.

### Preview and deletion controls

**Use `organize --dry-run` to preview all actions.** By default, moves and
compression run without prompting. Deletion prompts default to yes on Enter.

| Option | Effect |
| --- | --- |
| `--dry-run`, `-n` | Preview only, available with `organize` |
| `--never-delete` | Skip deletion requests. Moves and compression still remove originals from their source paths. |
| `--always-delete` | Approve deletions without asking |
| `--include-hidden` | Include hidden entries |
| `--quiet`, `-q` | Suppress non-error messages |

Choose at most one of `--never-delete` and `--always-delete`. The preview
respects `--never-delete` and skips files that compression would leave alone
(`.zip`, `.rar`, `.7z`, `.tar`, `.gz` and `.bz2`). It does not attempt writes
or guarantee that the destination will be writable.

### Exit status

`organize` and `delete-unpacked` continue after individual action failures.
They return `1` if any action failed, including cleanup after a successful
move, and `130` on keyboard interruption. A completed run with only successful
actions or intentional skips returns `0`. A directory that differs from its
archive is a skip.

## Search inside archives

With `check_archive: true`, a file rule checks the archive itself first, then
its entries if needed. A matching entry triggers the action on the **whole
archive**. For example, this moves a ZIP containing `reports/invoice.pdf`.
It also matches standalone PDFs.

```yaml
- name: Collect PDFs and archives containing PDFs
  check_archive: true
  conditions:
    end: ".pdf"
  action:
    type: move
    target: "documents/"
```

Supported formats include ZIP, RAR, 7Z, GZ, BZ2, XZ and compressed TAR
archives (TAR.GZ/TGZ, TAR.BZ2/TBZ, TAR.XZ/TXZ).

## Find unpacked copies

`delete-unpacked` compares archives with corresponding extracted directories,
such as `release.zip` and `release/`. It requires no YAML file. Start with
`--never-delete` to report matches without removing anything.

```bash
unclutter-directory delete-unpacked ~/Downloads --never-delete
```

Omit the flag for interactive confirmation before removing matching extracted
directories. The archive stays in place. The tool compares the contents again
after confirmation and skips deletion if they no longer match.
Use `--include-hidden` to include hidden entries in the comparison.

To check for a matching extracted directory after moving an archive, set
`delete_unpacked_on_match` on the rule at the same level as `conditions`.
The usual deletion controls apply.

```yaml
- name: Move ZIP files and check for unpacked copies
  delete_unpacked_on_match: true
  conditions:
    end: ".zip"
  action:
    type: move
    target: "Archives/"
```

## Development 👩💻

### Project Setup

```bash
git clone https://github.com/zirition/unclutter-directory
cd unclutter-directory
uv sync --dev  # Install with development dependencies
```


## Testing

```bash
uv run pytest
```


## License 📄

MIT License

## Contribute 🤝

We welcome contributions! Whether it's bug reports, feature requests, documentation improvements, or code contributions, your help is appreciated.

To contribute:

1. Fork the repository
2. Create a new branch for your feature or bugfix
3. Submit a pull request with a clear description of your changes

---

## Support 💬

Have questions, found a bug, or want to request a feature?

- 🐞 Open an issue on GitHub: [https://github.com/zirition/unclutter-directory/issues](https://github.com/zirition/unclutter-directory/issues)
