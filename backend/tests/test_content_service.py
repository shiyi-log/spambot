from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models import Base
from app.services.content import publish_content, published_content, rollback_content, validate_content


async def _session_factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, expire_on_commit=False)


async def test_seed_publish_and_rollback() -> None:
    engine, factory = await _session_factory()
    async with factory() as session:
        initial = await published_content(session)
        assert initial.version == 1
        assert initial.attachment_paths["message.thanks"] is None
        assert initial.texts["button.recent.yes"] == "Yes"
        published = await publish_content(
            session,
            {"message.thanks": "Done", "button.recent.yes": "Recently limited"},
            attachment_changes={"message.thanks": ".gitkeep"},
        )
        assert published.version == 2
        current = await published_content(session)
        assert current.texts["message.thanks"] == "Done"
        assert current.attachment_paths["message.thanks"] == ".gitkeep"
        assert current.keyboards["keyboard.recent"][0][0] == "Recently limited"
        rolled_back = await rollback_content(session, 1)
        assert rolled_back.version == 3
        restored = await published_content(session)
        assert restored.texts["message.thanks"].startswith("No problem")
        assert restored.attachment_paths["message.thanks"] is None
    await engine.dispose()


def test_validation_rejects_duplicate_buttons() -> None:
    from app.messages.baseline import CONTENTS

    texts = {item.key: item.text for item in CONTENTS}
    texts["button.recent.no"] = texts["button.recent.yes"]
    try:
        validate_content(texts)
    except ValueError as exc:
        assert "duplicate button labels" in str(exc)
    else:
        raise AssertionError("duplicate labels were accepted")


def test_validation_preserves_required_placeholders() -> None:
    from app.messages.baseline import CONTENTS

    texts = {item.key: item.text for item in CONTENTS}
    texts["message.limited"] = "Limited until {limited_until_utc}"
    try:
        validate_content(texts)
    except ValueError as exc:
        assert "placeholder mismatch" in str(exc)
    else:
        raise AssertionError("missing placeholders were accepted")


def test_validation_rejects_malformed_placeholders() -> None:
    from app.messages.baseline import CONTENTS

    texts = {item.key: item.text for item in CONTENTS}
    texts["message.limited"] = "Limited until {limited_until_utc"
    try:
        validate_content(texts)
    except ValueError as exc:
        assert "expected '}'" in str(exc)
    else:
        raise AssertionError("malformed placeholders were accepted")


def test_validation_enforces_telegram_message_limit() -> None:
    from app.messages.baseline import CONTENTS

    texts = {item.key: item.text for item in CONTENTS}
    texts["message.thanks"] = "x" * 4097
    try:
        validate_content(texts)
    except ValueError as exc:
        assert "Telegram limit" in str(exc)
    else:
        raise AssertionError("oversized message was accepted")


def test_attachment_validation_rejects_unsafe_paths(tmp_path) -> None:
    from app.services.content import validate_attachments

    (tmp_path / "ok.pdf").write_bytes(b"test")
    validate_attachments({"message.thanks": "ok.pdf"}, tmp_path)
    for value in ("../secret.txt", "/etc/passwd"):
        try:
            validate_attachments({"message.thanks": value}, tmp_path)
        except ValueError as exc:
            assert "relative" in str(exc)
        else:
            raise AssertionError("unsafe attachment path was accepted")
    try:
        validate_attachments({"button.recent.yes": "ok.pdf"}, tmp_path)
    except ValueError as exc:
        assert "only supported for messages" in str(exc)
    else:
        raise AssertionError("button attachment was accepted")
