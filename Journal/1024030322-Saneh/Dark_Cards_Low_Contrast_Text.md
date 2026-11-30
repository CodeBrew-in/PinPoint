# Text Too Dim on the Dark Cards

## Error / Problem

After the black cards were applied to every page, some text could hardly be read.

- The red error message on the sign-in card (`text-danger`, a dark red) sat on a charcoal background.
- The password rules on the sign-up card (`text-ink/70`, dark grey) had almost no contrast, so unmet rules looked blank.
- Ticked rules (`text-teal-dark`) and the red "Delete my account" button had the same problem.

The default state of every page looked right, so none of this showed up in the first checks. It appeared when I took screenshots of the states: a wrong password, a half-filled sign-up form.

### Common Causes

- The text colours were chosen for a light page. The cards then became dark, and nothing reminded us that the colours had to change with them.
- Error, hint and success text is only visible in the less common states of a screen, so it was easy to miss.
- The colour classes are used in many files, so fixing them one file at a time would have left some behind.

## Solution

### Implemented Solutions

- Added lighter twins inside dark cards in `frontend-redesign/src/index.css`:
  - `.card .text-danger` and `.btn-secondary.text-danger` now use a light red
  - `.card .text-teal-dark` uses a light green
  - `.card .text-ink/70` and `.card .border-ink/40` use translucent white
- Gave the secondary button a `btn-secondary` class so the rule can find it.
- No page files needed to change.
- The fix is on branch `fix/dark-card-contrast`.

### Result

I checked in the browser that the wrong-password message and every sign-up rule (met and unmet) are readable on the card.
`tsc -b` still passes.

## Lesson

- When a global colour changes, check the states as well as the default view: error, hint, success, disabled and empty.
- Screenshots of the awkward states catch problems that a quick look at the normal page does not.
- A rule scoped to `.card` fixed every page at once, which is better than editing each file.
