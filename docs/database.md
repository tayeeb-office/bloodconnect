# Database schema

SQL: [`schema.sql`](schema.sql). The app uses it on SQLite. The 20% version also ran on PostgreSQL 16 without changes, the additions since then have not been tried there yet.

![Schema](img/schema.png)

The picture is from the 20% stage. Added later: the table `sessions`, and in `donors` the columns `max_travel_km`, `reported_unreachable`, `has_second_phone`, `past_requests` and `past_accepted` for the ML score.

| Table | One row is |
|---|---|
| `users` | a login with a role: hospital, donor or admin |
| `hospitals` | a hospital and its graph node |
| `donors` | a donor. `user_id` is empty when there is no login. `approval_status` is pending, approved or rejected, and `added_by` is volunteer, admin or seed |
| `requests` | one blood request (group, units, urgency, date) |
| `matches` | one blood unit offered to one donor. Rows with status `donated` are the donation history |
| `audit_log` | one important action |
| `sessions` | one login. Only a hash of the cookie is saved. Added at the 50% stage |
| `settings` | one rule the admin can change. Added to the six tables in the plan |

The database blocks two hard rules by itself: one unit per donor per day, and one donor per unit.
Declined and cancelled matches do not count, so the donor and the unit become free again.
A new donor is `pending` by default, so nobody is used in matching by accident before an admin approves.
The 120-day gap and the approval are checked by the engine, not by the database.
