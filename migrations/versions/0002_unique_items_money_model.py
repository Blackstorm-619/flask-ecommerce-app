"""unique items money model

Items are unique (one owner, no stock); cart entries and orders no longer
carry a quantity; one cart entry / review per (user, item).

Revision ID: d17f5a9ef346
Revises: f5f577cf937d
Create Date: 2026-12-26 22:15:43.460472

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'd17f5a9ef346'
down_revision = 'f5f577cf937d'
branch_labels = None
depends_on = None


def upgrade():
    # Data clean-up so the new constraints can be applied to existing rows:
    # keep the oldest cart entry / review per (user, item) and backfill status.
    op.execute(
        "DELETE FROM cart WHERE id NOT IN "
        "(SELECT MIN(id) FROM cart GROUP BY user_id, item_id)"
    )
    op.execute(
        "DELETE FROM review WHERE id NOT IN "
        "(SELECT MIN(id) FROM review GROUP BY user_id, item_id)"
    )
    op.execute("UPDATE \"order\" SET status = 'Pending' WHERE status IS NULL")

    with op.batch_alter_table('cart', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_cart_user_id'), ['user_id'], unique=False)
        batch_op.create_unique_constraint(batch_op.f('uq_cart_user_id'), ['user_id', 'item_id'])
        batch_op.drop_column('quantity')

    with op.batch_alter_table('item', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('uq_item_description'), type_='unique')
        batch_op.create_index(batch_op.f('ix_item_owner'), ['owner'], unique=False)
        batch_op.drop_column('stock')

    with op.batch_alter_table('order', schema=None) as batch_op:
        batch_op.alter_column('status',
               existing_type=sa.VARCHAR(length=20),
               nullable=False)
        batch_op.create_index(batch_op.f('ix_order_user_id'), ['user_id'], unique=False)
        batch_op.drop_column('quantity')

    with op.batch_alter_table('review', schema=None) as batch_op:
        batch_op.create_unique_constraint(batch_op.f('uq_review_user_id'), ['user_id', 'item_id'])


def downgrade():
    with op.batch_alter_table('review', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('uq_review_user_id'), type_='unique')

    with op.batch_alter_table('order', schema=None) as batch_op:
        batch_op.add_column(sa.Column('quantity', sa.INTEGER(), nullable=False, server_default='1'))
        batch_op.drop_index(batch_op.f('ix_order_user_id'))
        batch_op.alter_column('status',
               existing_type=sa.VARCHAR(length=20),
               nullable=True)

    with op.batch_alter_table('item', schema=None) as batch_op:
        batch_op.add_column(sa.Column('stock', sa.INTEGER(), nullable=False, server_default='1'))
        batch_op.drop_index(batch_op.f('ix_item_owner'))
        batch_op.create_unique_constraint(batch_op.f('uq_item_description'), ['description'])

    with op.batch_alter_table('cart', schema=None) as batch_op:
        batch_op.add_column(sa.Column('quantity', sa.INTEGER(), nullable=True, server_default='1'))
        batch_op.drop_constraint(batch_op.f('uq_cart_user_id'), type_='unique')
        batch_op.drop_index(batch_op.f('ix_cart_user_id'))
