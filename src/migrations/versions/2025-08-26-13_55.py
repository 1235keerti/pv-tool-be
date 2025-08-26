"""Convert document intake source to integer and add intake_by column

Revision ID: e9562c57e3e4
Revises: ae146f7bda9f
Create Date: 2025-08-26 13:55:05.028766

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'e9562c57e3e4'
down_revision = 'ae146f7bda9f'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create a temporary column for the conversion
    op.add_column('document_intake_history', sa.Column('source_new', sa.Integer(), nullable=True))
    
    # Convert enum values to integers - handle only existing enum values
    op.execute("""
        UPDATE document_intake_history 
        SET source_new = CASE 
            WHEN source::text = 'USER_UPLOAD' THEN 1
            WHEN source::text = 'SYSTEM_UPLOAD' THEN 2
        END
    """)
    
    # Drop the old enum column and rename the new one
    op.drop_column('document_intake_history', 'source')
    op.alter_column('document_intake_history', 'source_new', 
                    new_column_name='source',
                    existing_type=sa.Integer(),
                    nullable=False)
    
    # Add intake_by column
    op.add_column('document_intake_history', sa.Column('intake_by', sa.String(length=50), nullable=True))
    
    # Drop the enum type
    op.execute('DROP TYPE IF EXISTS documentintakesource')


def downgrade() -> None:
    # Create the enum type
    op.execute("CREATE TYPE documentintakesource AS ENUM ('USER_UPLOAD', 'SYSTEM_UPLOAD')")
    
    # Create a temporary column for the conversion
    op.add_column('document_intake_history', sa.Column('source_old', postgresql.ENUM('USER_UPLOAD', 'SYSTEM_UPLOAD', name='documentintakesource'), nullable=True))
    
    # Convert integers back to enum values
    op.execute("""
        UPDATE document_intake_history 
        SET source_old = CASE 
            WHEN source = 1 THEN 'USER_UPLOAD'::documentintakesource
            WHEN source = 2 THEN 'SYSTEM_UPLOAD'::documentintakesource
        END
    """)
    
    # Drop the integer column and rename the enum column
    op.drop_column('document_intake_history', 'source')
    op.alter_column('document_intake_history', 'source_old',
                    new_column_name='source',
                    existing_type=postgresql.ENUM('USER_UPLOAD', 'SYSTEM_UPLOAD', name='documentintakesource'),
                    nullable=False)
    
    # Drop the intake_by column
    op.drop_column('document_intake_history', 'intake_by')
