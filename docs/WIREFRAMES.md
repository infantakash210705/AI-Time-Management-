# Wireframes and design notes

Low-fidelity wireframes (ASCII) of the main screens, then the visual language. Final screens are built from these (`frontend/src/pages`). No screenshots are included because the build environment had no graphical browser.

## Shell (all pages)
```
+------------+--------------------------------------------------------------+
| 10:42      | ( Ask or tell me: "add task ... by Friday" ... ) [Voice] [Send] (bell 3)
| Fri 13 Nov +--------------------------------------------------------------+
|            | PAGE TITLE                                    [primary action] |
| Today      |                                                                |
| Tasks      |  page content                                                  |
| Planner    |                                                                |
| Time trkr  |                                                                |
| INTELLIGENCE                                                                |
| AI insights|                                                                |
| Reports    |                                                                |
| Proj balance                                                                |
| TEAM (mgr) |                                                                |
| PROJECT    |                                                                |
| Settings   |                                                                |
| [user] out |                                                                |
+------------+--------------------------------------------------------------+
```

## Today (dashboard)
```
Today                                                   [Plan my day with AI]
+------------------------------------------------------------------------------+
| Day ribbon                       Tracked 3 h 10, productive 2 h 40            |
| 06 07 08 09 10 11 12 13 14 15 16 17 18 19 20 21                               |
| [shaded = predicted focus] [== meetings ==]      meetings lane                |
|                 [== AI focus block ==] [== AI focus ==]    focus lane         |
|        [tracked Development][tracked Meetings]  | now     tracked lane         |
+------------------------------------------------------------------------------+
| Up next (tasks, due, priority, Start)         | Timer  00:12:44 [Stop]        |
| AI recommendations (strategy + action)        | Wellbeing radar: 2 gauges     |
|                                               | This week: tracked/productive |
+------------------------------------------------------------------------------+
```

## Tasks
```
Quick add: [ Prepare demo slides by Friday 5pm, high, 2 hours ]  [Preview] [Add]
Understood: Prepare demo slides - due Fri 17:00 - High - 2 h - Documentation
[My tasks v] [All projects v] [search]
+-- To do ---------+-- In progress -----+-- Done -----------+
| card: title  [High]| card ... progress |                    |
| project/category   | [====>   ] 40%    |                    |
| due, est, tracked  | [Start][Done][Edit]|                    |
+--------------------+--------------------+--------------------+
```

## Planner
```
[Auto-plan 7 days] [Rebalance] [Add event]      note: planned 11 h, 0 conflicts
          Mon   Tue   Wed   Thu   Fri
 08 |
 09 |     [Focus: report]  [standup]
 10 |  [Focus: review]  ...
 Smart meeting scheduler: attendees [x] [x]  duration [30]  -> slots list [Book]
 Calendar & reminders: [Export .ics] [Import .ics]
```

## Time tracker
```
[Timer: task v, description, Start]   [Pomodoro 25:00 Start/Reset]
[Manual entry form]                   [Automatic tracking: app, title, minutes -> model says Development 92% -> Send]
Recent entries: when | what | duration | [category v] | source | delete
```

## AI insights
```
Weekly review paragraph
[7x24 predicted-productivity heat-map; best/low hours]  [7-day forecast bars]
[Anomaly detection: 2 gauges + alerts]  [Recommendations list]
[Time allocation table: estimate | adjusted | allocated | due]  [Language lab]
```

## Team / Project balance / Admin
```
Team:  card per member: status pill, 3 meters (burnout, procrastination, load), alerts, [details]
Balance: score gauge | team evenness | suggestions ; per project: complete %, elapsed %, schedule index, hours; burn-up chart
Admin: users table (role, manager, active), create user, retrain models, audit log
```

## Visual language
* **Concept**: a calm control room built around the day itself - the live clock in the left rail and the horizontal *day ribbon* are the signature elements.
* **Colour**: ink navy rail, fog-grey canvas, deep tide-teal for productive/primary data, sodium yellow for the "do this now" accent (primary buttons, today, active nav), coral only for risk and distraction.
* **Type**: Schibsted Grotesk (open-source, bundled locally - no network fonts), tabular numerals for all figures.
* **Accessibility**: labelled form controls, visible keyboard focus, `prefers-reduced-motion` respected, charts have text equivalents (tables, titles), colour is never the only signal (pills carry text).
* **Responsive**: rail collapses to a top bar below 860 px; grids fall to one column.
