# Schema

Schema version 1.

| Table | What it holds |
| --- | --- |
| `meta` | `key`, `value`: the build's game version, schema version, date and commit |
| `entries` | one row per piece of text; the columns are below |
| `kinds` | how many entries each kind has |
| `search` | full-text index over `title` and `text`; its `rowid` is `entries.rowid` |

## `entries`

| Column | What it holds |
| --- | --- |
| `id` | unique name of the entry |
| `kind` | `subtitle`, `shard`, `mail`, `internet`, `sms`, `codex`, `quest`, `file`, `tarot` or `transcript` |
| `source` | which game the entry comes from: the base game or Phantom Liberty |
| `journal_id` | the journal entry's own id; for a `subtitle`, its string id as decimal text |
| `path` | the journal path, joined with `/` |
| `title`, `text` | the text, in English |
| `contact`, `category`, `quest_type`, `address` | set for the kinds that have one |
| `scene`, `line` | a spoken line's scene, and its place in it |
| `speaker`, `addressee` | who says a line, and to whom |
| `speaker_key`, `addressee_key` | the same names in lower case, for matching |
| `data` | the full record as JSON |

A `transcript` is a recorded line that has no English text in the game. `transcribe.py` wrote it down from the recording, so it
can mishear, and it is not the game's own text. A test on 40 lines with known text found 55
differences in 394 words, many of them spelling, such as `going` for `goin'`.

A string id can have more than one `subtitle` row, one per scene that uses it. The quest database's `lines.string_id` joins to
`journal_id`, for both kinds.
