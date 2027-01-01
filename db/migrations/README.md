# Migrations

A version of LMconman that changes the database brings one file here, named by the version: `0.0.2.sql`. A version that leaves the database alone brings none.

`install/migrate.sh` applies every file the database does not have yet, the oldest version first, whatever version it comes from, and records each in the table `migrations`. It dumps the database first, and all of them are applied, or none.

**Writing one:**

- Change the schema's own files, `db/accounts.sql`, `db/connections.sql` or `db/conversations.sql`, as if there were no database yet, and write in the migration what brings an existing database to the same place. It may add, change, move or remove anything.
- It runs as the owner role, in a transaction with the others, with the app role's name as `:"app_user"`. Leave out `BEGIN`, `COMMIT` and `ROLLBACK`.
- A function whose arguments or answer change has to be dropped and created again, and granted to the app role again.
- What `db/seed.sql` adds is added after the migrations, so a new setting needs no migration.
- **Once its version is released, a file never changes.** A mistake in it is put right by the next version's.

`tests/db/test_upgrade.sh` brings a database from each released version to this one, and compares its schema with a new one's.
