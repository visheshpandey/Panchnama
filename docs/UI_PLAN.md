# UI plan: make everything easy to find

## What was hard to find
1. The app opened on an empty question box, with no summary of the case.
2. Eight equal tabs gave no hint of what matters; on a phone most were off-screen.
3. Tabs scrolled away on long pages.
4. No search. Finding a person, file or phrase meant guessing the right tab.
5. Contradictions was one very long page.

## What good products do
| Source | Pattern |
|---|---|
| Stripe Dashboard docs | Most-used items first in the sidebar, lesser ones grouped; a home page with the overview |
| Nielsen Norman Group, vertical navigation | Visible text labels on desktop, left aligned, less important items last |
| GOV.UK, navigate a service | Product name links home; search says what it searches |
| Pinecone and Swell consoles (21st.dev Sites) | Sidebar with counts; home lists what needs attention |
| Command palettes (21st.dev) | One box, results grouped by kind, full keyboard control |

## What we built
- Left menu, always visible: Overview, Ask / Findings / Case file.
- Overview: ask box, conflicts to check first, people, key times, all records.
- "Search the case" on every page (Ctrl+K or /): sections, names, records, contradictions, text.
- Contradictions as a one-line list that opens in place.
- Links that open a given person, contradiction or question.

## Check
Reach each of these from any page in two steps or fewer: a person, a phone number, a file, a conflict, a phrase.
