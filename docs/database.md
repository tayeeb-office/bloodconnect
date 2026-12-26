# Database schema

SQL: [`schema.sql`](schema.sql). It was run on SQLite and on PostgreSQL 16 without changes.

![Schema](img/schema.png)

| Table | One row is |
|---|---|
| `users` | a login with a role: hospital, donor or admin |
| `hospitals` | a hospital and its graph node |
| `donors` | a donor. `user_id` is empty when there is no login. `approval_status` is pending, approved or rejected, and `added_by` is volunteer, admin or seed |
| `requests` | one blood request (group, units, urgency, date) |
| `matches` | one blood unit offered to one donor. Rows with status `donated` are the donation history |
| `audit_log` | one important action |
| `settings` | one rule the admin can change. Added to the six tables in the plan |

The database blocks two hard rules by itself: one unit per donor per day, and one donor per unit.
Declined and cancelled matches do not count, so the donor and the unit become free again.
A new donor is `pending` by default, so nobody is used in matching by accident before an admin approves.
The 120-day gap and the approval are checked by the engine, not by the database.
