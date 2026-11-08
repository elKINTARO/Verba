from sqlalchemy import text

INDEX = "ix_message_translations_created_at"

WINDOW_QUERY = (
    "SELECT date_trunc('day', created_at AT TIME ZONE 'UTC'), model, cached, count(*) "
    "FROM message_translations "
    "WHERE created_at >= now() - interval '30 days' "
    "GROUP BY 1, 2, 3"
)


async def test_the_index_exists_after_migration(session):
    found = await session.scalar(
        text("SELECT indexdef FROM pg_indexes WHERE indexname = :name"), {"name": INDEX}
    )

    assert found is not None
    assert "created_at" in found


async def test_the_usage_window_is_a_shape_the_index_can_answer(session):
    await session.execute(text("SET LOCAL enable_seqscan = off"))

    plan = "\n".join(row[0] for row in (await session.execute(text(f"EXPLAIN {WINDOW_QUERY}"))))

    assert INDEX in plan, plan
