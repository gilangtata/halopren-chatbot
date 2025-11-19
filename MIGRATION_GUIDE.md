# Database Migration Guide

## Prerequisites

Before running migrations, ensure:
1. ✅ Docker containers are running (`make up`)
2. ✅ Python virtual environment is set up
3. ✅ Dependencies are installed

## Initial Setup

### 1. Start Database Container

```bash
# Start PostgreSQL and MinIO
make up

# Check health
make health
```

### 2. Setup Python Virtual Environment

```bash
# Create venv
python3 -m venv venv

# Activate venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Run Initial Migrations

```bash
# Run all pending migrations
make db-migrate
```

Expected output:
```
🔄 Running database migrations...
INFO  [alembic.runtime.migration] Running upgrade  -> 001, create extensions
INFO  [alembic.runtime.migration] Running upgrade 001 -> 002, create projects and api_keys tables
INFO  [alembic.runtime.migration] Running upgrade 002 -> 003, create documents and chunks tables
INFO  [alembic.runtime.migration] Running upgrade 003 -> 004, create conversations and messages tables
INFO  [alembic.runtime.migration] Running upgrade 004 -> 005, create vector and fulltext indexes
✅ Database migrations completed
```

### 4. Verify Migration Status

```bash
# Check current revision
make db-migrate-status

# View migration history
make db-migrate-history
```

---

## Creating New Migrations

### Scenario 1: Auto-generate from Model Changes

1. **Edit your model** (e.g., `app/models/project.py`):

```python
class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)

    # NEW COLUMN
    owner_email = Column(String(255), nullable=True)
```

2. **Generate migration**:

```bash
make db-migrate-auto MSG="add owner_email to projects"
```

3. **Review generated file** in `alembic/versions/`:

```bash
# File: alembic/versions/006_add_owner_email_to_projects.py
def upgrade() -> None:
    op.add_column('projects', sa.Column('owner_email', sa.String(255), nullable=True))

def downgrade() -> None:
    op.drop_column('projects', 'owner_email')
```

4. **Run migration**:

```bash
make db-migrate
```

### Scenario 2: Manual Migration

For complex changes that can't be auto-detected:

1. **Create empty migration file**:

```bash
make db-migrate-manual MSG="add custom indexes"
```

2. **Edit the generated file**:

```python
def upgrade() -> None:
    op.create_index('idx_projects_created_at', 'projects', ['created_at'])
    op.create_check_constraint(
        'chk_projects_name_length',
        'projects',
        'length(name) >= 3'
    )

def downgrade() -> None:
    op.drop_constraint('chk_projects_name_length', 'projects')
    op.drop_index('idx_projects_created_at', 'projects')
```

3. **Run migration**:

```bash
make db-migrate
```

---

## Common Migration Tasks

### Add a New Column

```python
def upgrade() -> None:
    op.add_column('projects',
        sa.Column('status', sa.String(20), server_default='active'))
```

### Rename a Column

```python
def upgrade() -> None:
    op.alter_column('projects', 'name', new_column_name='project_name')
```

### Change Column Type

```python
def upgrade() -> None:
    op.alter_column('projects', 'description',
                    type_=sa.Text(),
                    existing_type=sa.String(500))
```

### Add Foreign Key

```python
def upgrade() -> None:
    op.add_column('documents', sa.Column('owner_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'fk_documents_owner',
        'documents', 'users',
        ['owner_id'], ['id'],
        ondelete='SET NULL'
    )
```

### Add Index

```python
def upgrade() -> None:
    op.create_index('idx_projects_slug', 'projects', ['slug'], unique=True)
```

### Data Migration

```python
def upgrade() -> None:
    # 1. Add new column
    op.add_column('projects', sa.Column('status', sa.String(20)))

    # 2. Migrate data
    connection = op.get_bind()
    connection.execute(
        sa.text("UPDATE projects SET status = 'active' WHERE is_active = true")
    )
    connection.execute(
        sa.text("UPDATE projects SET status = 'inactive' WHERE is_active = false")
    )

    # 3. Make column non-nullable
    op.alter_column('projects', 'status', nullable=False)
```

---

## Rollback Migrations

### Rollback Last Migration

```bash
make db-migrate-downgrade
```

### Rollback to Specific Revision

```bash
# Using alembic directly
source venv/bin/activate
alembic downgrade 003
```

### Rollback All Migrations

```bash
# WARNING: This will drop all tables!
source venv/bin/activate
alembic downgrade base
```

---

## Troubleshooting

### Problem: "venv not found"

**Solution:**
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Problem: "Target database is not up to date"

**Solution:**
```bash
# Check current revision
make db-migrate-status

# If database exists but not stamped
source venv/bin/activate
alembic stamp head
```

### Problem: "Can't locate revision identified by 'xxx'"

**Solution:**
```bash
# View all revisions
make db-migrate-history

# Stamp to correct revision
make db-migrate-stamp REV=005
```

### Problem: Migration conflicts

**Solution:**
```bash
# View all heads
source venv/bin/activate
alembic heads

# Merge if multiple heads exist
alembic merge -m "merge heads" head1 head2
```

### Problem: Database connection error

**Solution:**
```bash
# 1. Check if database is running
make health

# 2. Verify database credentials in .env
cat .env | grep POSTGRES

# 3. Test database connection
make db-shell
# Then: \q to exit
```

---

## Best Practices

### ✅ DO:

1. **Always review** auto-generated migrations before running them
2. **Test migrations** in development before production
3. **Keep migrations small** and focused on one change
4. **Add both upgrade and downgrade** functions
5. **Use descriptive names** for migrations
6. **Backup database** before running migrations in production

### ❌ DON'T:

1. **Don't edit** migrations that have already been applied
2. **Don't delete** migration files that have been committed
3. **Don't skip** migration versions
4. **Don't run migrations** directly in production without testing
5. **Don't forget** to add indexes for foreign keys

---

## Production Deployment

### Step-by-step Process

1. **Test in development**:
```bash
make db-migrate
# Verify everything works
```

2. **Backup production database**:
```bash
make db-backup FILE=prod_backup_$(date +%Y%m%d).sql
```

3. **Apply migrations**:
```bash
source venv/bin/activate
alembic upgrade head
```

4. **Verify migration**:
```bash
make db-migrate-status
make db-status
```

5. **Test application**:
```bash
make health
# Run integration tests
```

6. **Rollback if needed**:
```bash
# If something goes wrong
alembic downgrade -1
# Restore from backup if necessary
make db-restore FILE=prod_backup_20250114.sql
```

---

## Available Make Commands

| Command | Description |
|---------|-------------|
| `make db-migrate` | Run all pending migrations |
| `make db-migrate-auto MSG="..."` | Auto-generate migration from models |
| `make db-migrate-manual MSG="..."` | Create empty migration file |
| `make db-migrate-downgrade` | Rollback last migration |
| `make db-migrate-status` | Show current migration status |
| `make db-migrate-history` | Show all migration history |
| `make db-migrate-stamp REV=head` | Stamp database to specific revision |

---

## Examples

### Example 1: Add a new table

```python
# app/models/notification.py
class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
```

```bash
# Generate migration
make db-migrate-auto MSG="add notifications table"

# Review and apply
make db-migrate
```

### Example 2: Modify existing table

```python
# app/models/project.py - add new columns
class Project(Base):
    # ... existing columns ...
    max_documents = Column(Integer, default=100)
    tier = Column(String(20), default="free")
```

```bash
# Generate migration
make db-migrate-auto MSG="add max_documents and tier to projects"

# Apply
make db-migrate
```

### Example 3: Complex data migration

```bash
# Create manual migration
make db-migrate-manual MSG="migrate user roles"
```

Edit the file:
```python
def upgrade() -> None:
    # Add new role column
    op.add_column('users', sa.Column('role', sa.String(20)))

    # Migrate data
    connection = op.get_bind()
    connection.execute(
        sa.text("UPDATE users SET role = 'admin' WHERE is_admin = true")
    )
    connection.execute(
        sa.text("UPDATE users SET role = 'user' WHERE is_admin = false")
    )

    # Set default and make non-nullable
    op.alter_column('users', 'role',
                    nullable=False,
                    server_default='user')

    # Drop old column
    op.drop_column('users', 'is_admin')

def downgrade() -> None:
    # Reverse the changes
    op.add_column('users', sa.Column('is_admin', sa.Boolean(), server_default='false'))
    connection = op.get_bind()
    connection.execute(
        sa.text("UPDATE users SET is_admin = true WHERE role = 'admin'")
    )
    op.drop_column('users', 'role')
```

```bash
# Apply
make db-migrate
```

---

## Additional Resources

- [Alembic Documentation](https://alembic.sqlalchemy.org/)
- [SQLAlchemy Documentation](https://docs.sqlalchemy.org/)
- Project models: `app/models/`
- Migration files: `alembic/versions/`
- Alembic config: `alembic.ini`
- Environment setup: `alembic/env.py`
