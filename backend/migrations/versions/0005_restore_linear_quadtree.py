"""Find parcels with the linear quadtree again: drop the GiST index and bring back parcel_quadkeys.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-26
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DROP INDEX ix_parcels_boundary_utm")
    op.execute("ALTER TABLE parcels DROP COLUMN boundary_utm")
    op.create_table(  # starts empty: fill it with python -m app.spatial.reindex (the pipeline runs it)
        "parcel_quadkeys",
        sa.Column("parcel_id", sa.Integer(), nullable=False),
        sa.Column("quadkey", sa.String(length=24, collation="C"), nullable=False,
                  comment="quadrant digits 0-3 from the root"),
        sa.Column("min_x", sa.Double(), nullable=False, comment="UTM 45N metres"),
        sa.Column("min_y", sa.Double(), nullable=False),
        sa.Column("max_x", sa.Double(), nullable=False),
        sa.Column("max_y", sa.Double(), nullable=False),
        sa.CheckConstraint("quadkey ~ '^[0-3]*$'", name=op.f("ck_parcel_quadkeys_quadkey_digits")),
        sa.CheckConstraint("min_x <= max_x AND min_y <= max_y", name=op.f("ck_parcel_quadkeys_bbox_order")),
        sa.ForeignKeyConstraint(["parcel_id"], ["parcels.id"], name=op.f("fk_parcel_quadkeys_parcel_id_parcels"),
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("parcel_id", "quadkey", name=op.f("pk_parcel_quadkeys")),
    )
    op.create_index("ix_parcel_quadkeys_quadkey", "parcel_quadkeys", ["quadkey"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_parcel_quadkeys_quadkey", table_name="parcel_quadkeys")
    op.drop_table("parcel_quadkeys")
    op.execute("ALTER TABLE parcels ADD COLUMN boundary_utm geometry(Polygon, 32645) "
               "GENERATED ALWAYS AS (ST_Transform(boundary, 32645)) STORED")
    op.execute("COMMENT ON COLUMN parcels.boundary_utm IS 'boundary in UTM 45N metres, for the spatial index'")
    op.execute("CREATE INDEX ix_parcels_boundary_utm ON parcels USING gist (boundary_utm) WHERE status = 'active'")
