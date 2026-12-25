# ADR-0012: Our own copy of a component library, and one list of colours for two looks

- Status: accepted (updated 2026-12-25: a button instead of the menu)
- Date: 2026-12-23

## Context
The first version of the workbench drew its own controls. They looked different in each browser (the
arrow of a dropdown touched its edge), there was only a light look, and every new control had to get
the keyboard and screen readers right by itself. Officers have this screen in front of them for a
whole working day. And we have to be able to explain and change every line of it.

## Decision
1. **The controls are shadcn/ui's, copied into the repo** (`apps/web/src/components/ui/`). That is how
   this library is meant to be used: it is not a package but code to take over. Each file is cut down
   to the parts and variants that the app uses, about 300 lines in all. Underneath is a package, Base
   UI: it has no look of its own, and gives menus, tick boxes and radio buttons their keyboard and
   screen-reader behaviour.
2. **`src/index.css` is the only file with colours.** Each has a name that says what it is for, and
   both its values on one line: `light-dark(#ffffff, #141414)`. The browser picks. The page looks as
   the computer is set, until the officer chooses; the choice is one word in the browser's storage,
   and `public/theme.js` puts it on the page before anything is painted.
3. **Black and white, and the icons have the colour.** Green pays, red does not, blue asks, amber
   warns. The words beside an icon always say the same, so nobody depends on seeing a colour.
4. **Paper stays paper.** A scanned page is evidence and looks the same in both looks. The yellow of a
   highlighter keeps its one meaning: a value was read here.
5. **A test measures the contrast** of every colour on everything it stands on, in both looks: 4.5 to
   1 for words, 3 to 1 for icons and for the edges of fields (WCAG AA).
6. **Dropdowns keep the browser's own list.** It works by keyboard, on a phone and with a screen
   reader; only the box and its arrow are ours.

## Consequences
- The app's code grew from 128 kB to 203 kB compressed. It is loaded once per version.
- A fix in Base UI comes with an update of the package. A change of shadcn/ui's own files does not
  reach us, unless we take it over by hand.
- Another component is `pnpm dlx shadcn@latest add <name>` in `apps/web`, then cut to what is used.
- The build translates `light-dark()` for browsers from before May 2024. That works because the look
  is switched on `html` and nowhere further in.

## Alternatives considered
- **A packaged library (MUI, Mantine, Ant Design):** many more components than the dozen that we need,
  a look of its own to argue with, and code that we could only configure.
- **Going on with our own controls:** no new packages, but every menu and radio group would repeat
  work that Base UI has done and tested.
- **A second colour in each class name (`dark:…`)**, the usual way with Tailwind: two decisions in
  every place, and a forgotten one shows only in the look that its author does not use. A few are
  left: a field or a button stands out by its edge in the light look, and by a lighter shade in the
  dark one.
- **A theme library with a React context:** the browser does this by itself, in three lines of CSS.

## Update (2026-12-25): one button instead of the menu
The look was chosen in a menu behind a small icon, with three entries: light, dark, as the computer. The owner of
this project asked for a dark look that was already there: it was too well hidden. An officer would miss it too.

- **A button now says what it does** ("Dark mode"), in the top bar and on the sign-in page. On a narrow screen
  only its icon is left, and a screen reader still reads the words.
- **"As the computer" needs no entry of its own.** Who changes back to the look that the computer has is no longer
  remembered as having chosen, and the page follows the computer again (`src/lib/theme.ts`).
- **The menu was our only one,** so its file is gone, and with it the code in Base UI that places a menu on the
  screen. The app went from 207 kB to 168 kB compressed. Twelve components are left, in about 240 lines.
