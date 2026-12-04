from unittest.mock import MagicMock, patch

import pytest

from app.services import ai, notifier
from app.services import devfeed as devfeed_service
from app.services import games as games_service


class TestGamesService:
    """Tests for games service."""

    @pytest.fixture
    def mock_conn(self):
        """Mock database connection."""
        mock = MagicMock()
        mock.cursor.return_value = mock
        mock.__enter__ = MagicMock(return_value=mock)
        mock.__exit__ = MagicMock(return_value=None)
        return mock

    def test_fetch_gamerpower(self, mock_conn, mock_redis):
        """Test fetch_gamerpower function."""
        sample_data = [
            {
                "id": 1,
                "title": "Test Game",
                "type": "Game",
                "platforms": "PC",
                "open_giveaway_url": "https://test.com",
                "thumbnail": "https://test.com/thumb.jpg",
                "end_date": "2025-12-31 23:59:59",
            }
        ]

        with patch("app.services.games.get_gamerpower_client") as mock_client:
            mock_client.return_value.get.return_value = MagicMock(status_code=200, json=lambda: sample_data, headers={})

            mock_redis["get"].return_value = None

            result = games_service.fetch_gamerpower()

            assert len(result) == 1
            assert result[0]["title"] == "Test Game"
            mock_redis["set"].assert_called_once()

    def test_fetch_gamerpower_cached(self, mock_redis):
        """Test fetch_gamerpower returns cached data."""
        cached_data = [{"source": "gamerpower", "external_id": "1", "title": "Cached"}]
        mock_redis["get"].return_value = cached_data

        result = games_service.fetch_gamerpower()

        assert result == cached_data

    def test_fetch_epic(self, mock_conn, mock_redis):
        """Test fetch_epic function."""
        sample_data = {
            "data": {
                "Catalog": {
                    "searchStore": {
                        "elements": [
                            {
                                "id": "epic-1",
                                "title": "Epic Game",
                                "price": {"totalPrice": {"discountPrice": 0}},
                                "promotions": {
                                    "promotionalOffers": [
                                        {
                                            "promotionalOffers": [
                                                {
                                                    "discountSetting": {"discountPercentage": 100},
                                                    "endDate": "2025-12-31T23:59:59.000Z",
                                                }
                                            ]
                                        }
                                    ]
                                },
                                "keyImages": [
                                    {
                                        "type": "Thumbnail",
                                        "url": "https://epic.com/thumb.jpg",
                                    }
                                ],
                                "offerType": "BASE_GAME",
                                "catalogNs": {"mappings": [{"pageSlug": "epic-game"}]},
                            }
                        ]
                    }
                }
            }
        }

        with patch("app.services.games.get_epic_client") as mock_client:
            mock_client.return_value.get.return_value = MagicMock(status_code=200, json=lambda: sample_data, headers={})

            mock_redis["get"].return_value = None

            result = games_service.fetch_epic()

            assert len(result) == 1
            assert result[0]["title"] == "Epic Game"
            assert result[0]["source"] == "epic"

    def test_fetch_all_games(self, mock_redis):
        """Test fetch_all_games combines both sources."""
        with patch(
            "app.services.games.fetch_gamerpower",
            return_value=[{"source": "gamerpower", "title": "GP Game"}],
        ):
            with patch(
                "app.services.games.fetch_epic",
                return_value=[{"source": "epic", "title": "Epic Game"}],
            ):
                result = games_service.fetch_all_games()

                assert len(result) == 2
                assert result[0]["source"] == "gamerpower"
                assert result[1]["source"] == "epic"

    def test_sync_games_new_items(self, mock_conn, mock_redis):
        """Test sync_games inserts new items."""
        items = [
            {
                "source": "gamerpower",
                "external_id": "1",
                "title": "New Game",
                "platform": "PC",
                "url": "https://test.com",
                "thumbnail": "https://test.com/thumb.jpg",
                "category": "Game",
                "end_date": "2025-12-31T23:59:59+00:00",
            },
        ]

        # Mock DB to return None (not exists)
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = None
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.execute.return_value = mock_cursor

        with patch("app.services.games.get_conn", return_value=mock_conn):
            with patch("app.services.games.fetch_all_games", return_value=items):
                with patch("app.services.notifier.notify_new_game") as mock_notify:
                    result = games_service.sync_games()

        assert len(result) == 1
        assert result[0]["title"] == "New Game"
        mock_notify.assert_called_once()

    def test_sync_games_existing_items(self, mock_conn, mock_redis):
        """Test sync_games updates existing items."""
        items = [
            {
                "source": "gamerpower",
                "external_id": "1",
                "title": "Updated Game",
                "platform": "PC",
                "url": "https://test.com",
                "thumbnail": "https://test.com/thumb.jpg",
                "category": "Game",
                "end_date": "2025-12-31T23:59:59+00:00",
            },
        ]

        # Mock DB to return existing row
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = {"id": 1}
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.execute.return_value = mock_cursor

        with patch("app.services.games.get_conn", return_value=mock_conn):
            with patch("app.services.games.fetch_all_games", return_value=items):
                with patch("app.services.notifier.notify_new_game") as mock_notify:
                    result = games_service.sync_games()

        assert len(result) == 1
        mock_notify.assert_not_called()  # No notification for existing

    def test_sync_games_wishlist_match(self, mock_conn, mock_redis):
        """Test sync_games matches wishlist items."""
        items = [
            {
                "source": "gamerpower",
                "external_id": "1",
                "title": "Wishlist Game",
                "platform": "PC",
                "url": "https://test.com",
                "thumbnail": "https://test.com/thumb.jpg",
                "category": "Game",
                "end_date": "2025-12-31T23:59:59+00:00",
            },
        ]

        # First call: check if game exists (None = new)
        # Second call: get wishlist names
        # Third call: get games for wishlist matching
        mock_cursor = MagicMock()
        mock_cursor.fetchone.side_effect = [
            None,
            None,
        ]  # Game not exists, no existing notification
        mock_cursor.fetchall.side_effect = [
            [{"name": "wishlist game"}],  # Wishlist names
            [
                {
                    "source": "gamerpower",
                    "external_id": "1",
                    "title": "Wishlist Game",
                    "platform": "PC",
                    "url": "https://test.com",
                    "end_date": "2025-12-31T23:59:59+00:00",
                    "wishlist_notified_at": None,
                }
            ],  # Games for matching
        ]
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.execute.return_value = mock_cursor

        with patch("app.services.games.get_conn", return_value=mock_conn):
            with patch("app.services.games.fetch_all_games", return_value=items):
                with patch("app.services.notifier.notify_new_game"):
                    with patch("app.services.notifier.notify_wishlist") as mock_wishlist:
                        games_service.sync_games()

        mock_wishlist.assert_called_once()

    def test_sync_games_reminder(self, mock_conn, mock_redis):
        """Test sync_games sends reminders for ending games."""
        items = [
            {
                "source": "gamerpower",
                "external_id": "1",
                "title": "Ending Soon",
                "platform": "PC",
                "url": "https://test.com",
                "thumbnail": "https://test.com/thumb.jpg",
                "category": "Game",
                "end_date": "2025-12-31T23:59:59+00:00",
            },
        ]

        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = None  # New game
        mock_cursor.fetchall.return_value = []  # No wishlist, no reminders needed
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.execute.return_value = mock_cursor

        with patch("app.services.games.get_conn", return_value=mock_conn):
            with patch("app.services.games.fetch_all_games", return_value=items):
                with patch("app.services.notifier.notify_new_game"):
                    with patch("app.services.notifier.notify_reminder") as mock_reminder:
                        games_service.sync_games()

        # Reminder not sent yet (game just added)
        mock_reminder.assert_not_called()


class TestDevFeedService:
    """Tests for devfeed service."""

    @pytest.fixture
    def mock_conn(self):
        mock = MagicMock()
        mock.cursor.return_value = mock
        mock.__enter__ = MagicMock(return_value=mock)
        mock.__exit__ = MagicMock(return_value=None)
        return mock

    def test_fetch_hn(self, mock_redis):
        """Test fetch_hn function."""
        mock_redis["get"].return_value = None

        with patch("app.services.devfeed.get_hn_client") as mock_client:
            mock_client.return_value.get.side_effect = [
                MagicMock(status_code=200, json=lambda: [1, 2, 3], headers={}),  # top stories
                MagicMock(
                    status_code=200,
                    json=lambda: {
                        "id": 1,
                        "title": "Story 1",
                        "url": "https://example.com/1",
                        "type": "story",
                    },
                    headers={},
                ),
                MagicMock(
                    status_code=200,
                    json=lambda: {"id": 2, "title": "Story 2", "type": "job"},
                    headers={},
                ),  # Not a story
                MagicMock(
                    status_code=200,
                    json=lambda: {
                        "id": 3,
                        "title": "Story 3",
                        "url": "https://example.com/3",
                        "type": "story",
                    },
                    headers={},
                ),
            ]

            result = devfeed_service.fetch_hn()

            assert len(result) == 2
            assert result[0]["source"] == "hackernews"
            assert result[0]["external_id"] == "1"

    def test_fetch_hn_cached(self, mock_redis):
        """Test fetch_hn returns cached data."""
        cached = [{"source": "hackernews", "external_id": "1", "title": "Cached"}]
        mock_redis["get"].return_value = cached

        result = devfeed_service.fetch_hn()

        assert result == cached

    def test_fetch_github(self, mock_redis):
        """Test fetch_github function."""
        mock_redis["get"].return_value = None

        with patch("app.services.devfeed.get_github_client") as mock_client:
            mock_client.return_value.get.return_value = MagicMock(
                status_code=200,
                json=lambda: [
                    {
                        "id": "notif-1",
                        "subject": {
                            "title": "Issue",
                            "url": "https://api.github.com/repos/owner/repo/issues/1",
                        },
                        "repository": {"html_url": "https://github.com/owner/repo"},
                    }
                ],
                headers={},
            )

            result = devfeed_service.fetch_github()

            assert len(result) == 1
            assert result[0]["source"] == "github"
            assert result[0]["external_id"] == "notif-1"

    def test_fetch_github_no_token(self, mock_redis):
        """Test fetch_github returns empty when no token."""
        with patch("app.services.devfeed.GITHUB_TOKEN", ""):
            result = devfeed_service.fetch_github()
            assert result == []

    def test_fetch_all_dev(self, mock_redis):
        """Test fetch_all_dev combines both sources."""
        with patch(
            "app.services.devfeed.fetch_hn",
            return_value=[{"source": "hackernews", "title": "HN"}],
        ):
            with patch(
                "app.services.devfeed.fetch_github",
                return_value=[{"source": "github", "title": "GH"}],
            ):
                result = devfeed_service.fetch_all_dev()
                assert len(result) == 2

    def test_sync_dev_new_items(self, mock_conn, mock_redis):
        """Test sync_dev inserts new items."""
        items = [
            {
                "source": "hackernews",
                "external_id": "1",
                "title": "HN Story",
                "url": "https://example.com",
            },
        ]

        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = None
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.execute.return_value = mock_cursor

        with patch("app.services.devfeed.get_conn", return_value=mock_conn):
            with patch("app.services.devfeed.fetch_all_dev", return_value=items):
                result = devfeed_service.sync_dev()

        assert len(result) == 1
        assert result[0]["title"] == "HN Story"

    def test_sync_dev_existing_items(self, mock_conn, mock_redis):
        """Test sync_dev updates existing items."""
        items = [
            {
                "source": "hackernews",
                "external_id": "1",
                "title": "Updated Story",
                "url": "https://example.com",
            },
        ]

        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = {"id": 1}
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.execute.return_value = mock_cursor

        with patch("app.services.devfeed.get_conn", return_value=mock_conn):
            with patch("app.services.devfeed.fetch_all_dev", return_value=items):
                result = devfeed_service.sync_dev()

        assert len(result) == 1


class TestAIService:
    """Tests for AI service."""

    def test_build_digest_no_items(self, mock_redis):
        """Test build_digest with no items."""
        mock_redis["get"].return_value = []

        with patch("app.services.ai.fetch_all_games", return_value=[]):
            with patch("app.services.ai.fetch_all_dev", return_value=[]):
                result = ai.build_digest()

        assert "No new items" in result

    def test_build_digest_with_items(self, mock_redis):
        """Test build_digest with items."""
        games = [
            {
                "source": "gamerpower",
                "title": "Free Game",
                "url": "https://test.com",
                "end_date": "2025-12-31T23:59:59+00:00",
            }
        ]
        dev = [{"source": "hackernews", "title": "HN Story", "url": "https://example.com"}]

        mock_redis["get"].return_value = None

        with patch("app.services.ai.fetch_all_games", return_value=games):
            with patch("app.services.ai.fetch_all_dev", return_value=dev):
                with patch("app.services.ai.openai.ChatCompletion.create") as mock_llm:
                    mock_llm.return_value = MagicMock(
                        choices=[MagicMock(message=MagicMock(content="Test digest"))],
                        usage=MagicMock(total_tokens=100),
                    )
                    result = ai.build_digest()

        assert "Test digest" in result

    def test_build_digest_token_budget_exceeded(self, mock_redis):
        """Test build_digest handles token budget."""
        games = [
            {
                "source": "gamerpower",
                "title": "Game " + str(i),
                "url": "https://test.com",
            }
            for i in range(100)
        ]
        dev = []

        mock_redis["get"].return_value = 100000  # Already at budget

        with patch("app.services.ai.fetch_all_games", return_value=games):
            with patch("app.services.ai.fetch_all_dev", return_value=dev):
                with patch("app.services.ai.LLM_TOKEN_BUDGET_PER_TENANT", 100000):
                    result = ai.build_digest()

        assert "budget" in result.lower() or "limit" in result.lower()

    def test_build_digest_llm_fallback(self, mock_redis):
        """Test build_digest falls back to next model on failure."""
        games = [{"source": "gamerpower", "title": "Free Game", "url": "https://test.com"}]
        dev = []

        mock_redis["get"].return_value = None

        with patch("app.services.ai.fetch_all_games", return_value=games):
            with patch("app.services.ai.fetch_all_dev", return_value=dev):
                with patch("app.services.ai.openai.ChatCompletion.create") as mock_llm:
                    mock_llm.side_effect = [
                        Exception("Rate limit"),
                        MagicMock(
                            choices=[MagicMock(message=MagicMock(content="Fallback digest"))],
                            usage=MagicMock(total_tokens=50),
                        ),
                    ]
                    with patch("app.services.ai.LLM_MODEL_FALLBACK_CHAIN", ["model1", "model2"]):
                        result = ai.build_digest()

        assert "Fallback digest" in result


class TestNotifierService:
    """Tests for notifier service."""

    def test_notify_new_game_no_config(self):
        """Test notify_new_game when no notification config."""
        game = {"title": "Test Game", "url": "https://test.com"}

        # Should not raise
        notifier.notify_new_game(game)

    def test_notify_wishlist_no_config(self):
        """Test notify_wishlist when no notification config."""
        game = {"title": "Wishlist Game", "url": "https://test.com"}

        notifier.notify_wishlist(game)

    def test_notify_reminder_no_config(self):
        """Test notify_reminder when no notification config."""
        game = {
            "title": "Ending Game",
            "url": "https://test.com",
            "end_date": "2025-12-31T23:59:59+00:00",
        }

        notifier.notify_reminder(game)

    def test_notify_new_game_with_ntfy(self):
        """Test notify_new_game with ntfy configured."""
        game = {
            "title": "Test Game",
            "url": "https://test.com",
            "thumbnail": "https://test.com/thumb.jpg",
        }

        with patch("app.services.notifier.NTFY_URL", "https://ntfy.sh/test"):
            with patch("app.services.notifier.requests.post") as mock_post:
                notifier.notify_new_game(game)
                mock_post.assert_called_once()

    def test_notify_new_game_with_email(self):
        """Test notify_new_game with email configured."""
        game = {"title": "Test Game", "url": "https://test.com"}

        with patch("app.services.notifier.SMTP_HOST", "smtp.example.com"):
            with patch("app.services.notifier.SMTP_USER", "user"):
                with patch("app.services.notifier.SMTP_PASS", "pass"):
                    with patch("app.services.notifier.SMTP_FROM", "from@test.com"):
                        with patch("app.services.notifier.SMTP_TO", "to@test.com"):
                            with patch("app.services.notifier.smtplib.SMTP") as mock_smtp:
                                notifier.notify_new_game(game)
                                mock_smtp.assert_called_once()
