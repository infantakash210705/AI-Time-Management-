# User stories and acceptance criteria

Roles: **Employee**, **Manager**, **Administrator**. Each story names where it is delivered and what proves it.

## Account and profile
1. *As an employee I can register and sign in so my data is private.* Passwords are hashed, wrong credentials are rejected, repeated failures are rate limited. (`auth`, test_auth_flow, test_login_rate_limit)
2. *As an employee I can set my working days/hours, lunch, focus-block length, daily target and peak time so plans fit my life.* (Settings; scheduler honours them - test_auto_schedule...)
3. *As an administrator I can create users, change roles, assign managers and disable accounts.* (Admin page, test_rbac_admin_endpoints)
4. *As any user I can download or erase all my data.* (Settings > Privacy, test_privacy_export_and_delete)

## Tasks and projects
5. *As an employee I can create a task in plain language ("finish report by Friday 5pm, high priority, 2 hours").* Due date, priority, duration, project and category are extracted. (Quick add, test_nlp_*)
6. *As an employee I can track progress and see overdue work.* Progress slider, status columns, overdue badges. (Tasks page)
7. *As a manager I can assign tasks to my team members; employees can only assign to themselves.* (test_task_lifecycle_assignment_rules_and_notifications)
8. *As a project owner I can set a budget and deadline and see whether the project is on track.* (Project balance page)

## Scheduling
9. *As an employee I can press "Plan my day/week" and get conflict-free focus blocks placed in my best hours before each deadline.* (test_auto_schedule_is_conflict_free..., ML_VALIDATION scheduler table)
10. *As an employee I am told - not silently overbooked - when a deadline cannot be met.* (test_scheduler_flags_impossible_deadlines...)
11. *As a meeting organiser I can see the best common free slots for several people and book one.* (Planner > Smart meeting scheduler, test_meeting_booking_and_slot_api)
12. *As a user I can see my plan in Outlook / Google / Apple Calendar.* ICS subscription URL and .ics export/import; optional Google sync. (Settings, test_calendar_events_attendees_ics_roundtrip_and_feed)
13. *When my workload or priorities change I can rebalance the plan.* (Planner > Rebalance, assistant)

## Time tracking and productivity
14. *As an employee I can run a timer, add manual entries and use a Pomodoro timer.* (Time tracker)
15. *As an employee I can let the tracker agent log my application usage automatically and see it categorised and linked to tasks.* (tracker-agent, test_automatic_tracking_ingest...)
16. *As an employee I can correct a wrong category and the system learns.* (entry dropdown, retrain loop)
17. *As an employee I can see when I am most and least productive and how next week looks.* (AI insights heat-map, forecast)
18. *As an employee I get personal recommendations with named strategies and free tools.* (Dashboard, AI insights)

## Wellbeing and management
19. *As an employee I am warned about burnout or procrastination early.* (Wellbeing radar, alerts)
20. *As a manager I am alerted when someone on my team shows warning signs and can see their pattern and advice.* (Team page, notifications, test_alerts_reach_user_and_manager)
21. *As a manager I can see who is over- or under-loaded and get rebalancing suggestions.* (Project balance, Team)

## Reminders and reporting
22. *As an employee I am reminded before deadlines, when work is overdue and before meetings/focus blocks - in the app, on the desktop and by e-mail.* (Bell, test_reminders_are_generated_once...)
23. *As a user I can produce time, productivity and task-completion reports for any period and export CSV/PDF.* (Reports, test_reports_csv_pdf_and_permissions)

## Natural language and voice
24. *As a user I can speak or type "add task ...", "start timer on ...", "stop timer", "plan my week", "schedule a meeting with Priya tomorrow for 30 minutes", "what is due", "mark ... done".* (top bar, test_assistant_via_api)

## Non-functional stories
25. *As an operator I can see health, metrics and logs.* (`/api/health`, `/api/metrics`, JSON logs, audit log)
26. *As an operator I can deploy with one command and put HTTPS in front.* (docker-compose, DEPLOYMENT.md)
