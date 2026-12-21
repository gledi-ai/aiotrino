# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
import datetime
from unittest.mock import AsyncMock, Mock, patch

import pytest
from aiohttp import ClientSession

import aiotrino.exceptions
from aiotrino import constants
from aiotrino.auth import BasicAuthentication
from aiotrino.client import TrinoStatus
from aiotrino.dbapi import Binary, Connection, Cursor, TimeFromTicks, connect


class aiter_mock:
    def __aiter__(self):
        async def gen():
            yield None

        return gen()


async def mock_execute():
    return aiter_mock()


@pytest.mark.asyncio
@patch("aiotrino.dbapi.aiotrino.client")
async def test_http_session_is_correctly_passed_in(mock_client):
    mock_client.TrinoQuery.return_value.execute.return_value = mock_execute()
    # GIVEN
    test_session = ClientSession()
    # test_session.proxies = {"http": "some.http.proxy:81", "https": "some.http.proxy:81"}

    # WHEN
    async with connect("sample_trino_cluster:443", http_session=test_session) as conn:
        curr = await conn.cursor()
        await curr.execute("SOME FAKE QUERY")

    # THEN
    _, request_kwargs = mock_client.TrinoRequest.call_args
    assert test_session == request_kwargs["http_session"]


@pytest.mark.asyncio
@patch("aiotrino.dbapi.aiotrino.client")
async def test_http_session_is_defaulted_when_not_specified(mock_client):
    mock_client.TrinoQuery.return_value.execute.return_value = mock_execute()
    # WHEN
    async with connect("sample_trino_cluster:443") as conn:
        curr = await conn.cursor()
        await curr.execute("SOME FAKE QUERY")

    # THEN
    _, request_kwargs = mock_client.TrinoRequest.call_args
    assert mock_client.TrinoRequest.http.ClientSession.return_value == request_kwargs["http_session"]


@pytest.mark.asyncio
@patch("aiotrino.dbapi.aiotrino.client")
async def test_tags_are_set_when_specified(mock_client):
    mock_client.TrinoQuery.return_value.execute.return_value = mock_execute()
    client_tags = ["TAG1", "TAG2"]
    async with connect("sample_trino_cluster:443", client_tags=client_tags) as conn:
        curr = await conn.cursor()
        await curr.execute("SOME FAKE QUERY")

    _, passed_client_tags = mock_client.ClientSession.call_args
    assert passed_client_tags["client_tags"] == client_tags


@pytest.mark.asyncio
@patch("aiotrino.dbapi.aiotrino.client")
async def test_role_is_set_when_specified(mock_client):
    mock_client.TrinoQuery.return_value.execute.return_value = mock_execute()
    roles = {"system": "finance"}
    async with connect("sample_trino_cluster:443", roles=roles) as conn:
        curr = await conn.cursor()
        await curr.execute("SOME FAKE QUERY")

    _, passed_role = mock_client.ClientSession.call_args
    assert passed_role["roles"] == roles


@pytest.mark.asyncio
async def test_hostname_parsing():
    https_server_with_port = Connection("https://mytrinoserver.domain:9999")
    assert https_server_with_port.host == "mytrinoserver.domain"
    assert https_server_with_port.port == 9999
    assert https_server_with_port.http_scheme == constants.HTTPS

    https_server_without_port = Connection("https://mytrinoserver.domain")
    assert https_server_without_port.host == "mytrinoserver.domain"
    assert https_server_without_port.port == constants.DEFAULT_TLS_PORT
    assert https_server_without_port.http_scheme == constants.HTTPS

    http_server_with_port = Connection("http://mytrinoserver.domain:9999")
    assert http_server_with_port.host == "mytrinoserver.domain"
    assert http_server_with_port.port == 9999
    assert http_server_with_port.http_scheme == constants.HTTP

    http_server_without_port = Connection("http://mytrinoserver.domain")
    assert http_server_without_port.host == "mytrinoserver.domain"
    assert http_server_without_port.port == 8080
    assert http_server_without_port.http_scheme == constants.HTTP

    http_server_with_path = Connection("http://mytrinoserver.domain/some_path")
    assert http_server_with_path.host == "mytrinoserver.domain/some_path"
    assert http_server_with_path.port == 8080
    assert http_server_with_path.http_scheme == constants.HTTP

    only_hostname = Connection("mytrinoserver.domain")
    assert only_hostname.host == "mytrinoserver.domain"
    assert only_hostname.port == 8080
    assert only_hostname.http_scheme == constants.HTTP

    only_hostname_with_path = Connection("mytrinoserver.domain/some_path")
    assert only_hostname_with_path.host == "mytrinoserver.domain/some_path"
    assert only_hostname_with_path.port == 8080
    assert only_hostname_with_path.http_scheme == constants.HTTP


@pytest.mark.parametrize(
    "host, port, http_scheme_input_argument, http_scheme_set",
    [
        ("https://mytrinoserver.domain:9999", None, None, constants.HTTPS),
        ("http://mytrinoserver.domain:9999", None, None, constants.HTTP),
        ("mytrinoserver.domain", constants.DEFAULT_TLS_PORT, None, constants.HTTPS),
        ("mytrinoserver.domain", constants.DEFAULT_PORT, None, constants.HTTP),
        ("mytrinoserver.domain", constants.DEFAULT_TLS_PORT, constants.HTTP, constants.HTTP),
        ("mytrinoserver.domain", constants.DEFAULT_PORT, constants.HTTPS, constants.HTTPS),
        ("mytrinoserver.domain", None, constants.HTTPS, constants.HTTPS),
        ("mytrinoserver.domain", None, None, constants.HTTP),
    ],
)
@pytest.mark.asyncio
async def test_setting_http_scheme(host, port, http_scheme_input_argument, http_scheme_set):
    connection = Connection(host, port, http_scheme=http_scheme_input_argument)
    assert connection.http_scheme == http_scheme_set


@pytest.mark.asyncio
async def test_description_is_none_when_cursor_is_not_executed():
    connection = Connection("sample_trino_cluster:443")
    async with await connection.cursor() as cursor:
        assert await cursor.get_description() is None


@pytest.mark.asyncio
async def test_error_when_auth_over_http():
    with pytest.raises(aiotrino.exceptions.TrinoAuthError, match="TLS/SSL is required for authentication"):
        Connection("mytrinoserver.domain", http_scheme=constants.HTTP, auth=BasicAuthentication("u", "p"))


@pytest.mark.asyncio
async def test_no_error_when_auth_over_https():
    Connection("mytrinoserver.domain", http_scheme=constants.HTTPS, auth=BasicAuthentication("u", "p"))


@pytest.mark.asyncio
async def test_error_when_auth_over_http_mentions_allow_insecure_auth():
    with pytest.raises(aiotrino.exceptions.TrinoAuthError, match="allow_insecure_auth=True"):
        Connection("mytrinoserver.domain", http_scheme=constants.HTTP, auth=BasicAuthentication("u", "p"))


@pytest.mark.asyncio
async def test_no_error_when_auth_over_http_with_allow_insecure_auth():
    connection = Connection(
        "mytrinoserver.domain",
        http_scheme=constants.HTTP,
        auth=BasicAuthentication("u", "p"),
        allow_insecure_auth=True,
    )
    assert connection.http_scheme == constants.HTTP
    request = connection._create_request()
    assert request._http_scheme == constants.HTTP
    await connection.close()


@pytest.mark.asyncio
@patch("aiotrino.dbapi.aiotrino.client")
async def test_stats_callback_passed_to_query(mock_client):
    mock_client.TrinoQuery.return_value.execute.return_value = mock_execute()

    def callback(_stats):
        pass

    async with connect("sample_trino_cluster:443") as conn:
        curr = await conn.cursor(stats_callback=callback)
        await curr.execute("SOME FAKE QUERY")

    _, query_kwargs = mock_client.TrinoQuery.call_args
    assert query_kwargs["stats_callback"] is callback


BIGINT_COLUMNS = [{"name": "rows", "type": "bigint", "typeSignature": {"rawType": "bigint", "arguments": []}}]


def _status(next_uri, rows, update_type=None, update_count=None):
    return TrinoStatus(
        id="q1",
        stats={},
        warnings=[],
        info_uri="http://coordinator/query.html?q1",
        next_uri=next_uri,
        update_type=update_type,
        update_count=update_count,
        rows=rows,
        columns=BIGINT_COLUMNS,
    )


async def _cursor_with_fake_request(statuses):
    conn = connect("coordinator", user="test")
    cur = await conn.cursor()
    cur._request.post = AsyncMock(return_value=Mock())
    cur._request.get = AsyncMock(return_value=Mock())
    cur._request.delete = AsyncMock(return_value=Mock(status=204))
    cur._request.process = AsyncMock(side_effect=statuses)
    return conn, cur


@pytest.mark.asyncio
async def test_cursor_close_does_not_cancel_finished_update_query():
    """Regression for https://github.com/trinodb/trino-python-client/issues/601: closing a cursor
    after an update statement must not DELETE an already-completed query."""
    conn, cur = await _cursor_with_fake_request(
        [
            _status("http://coordinator/v1/statement/q1/1", []),
            _status("http://coordinator/v1/statement/q1/2", [[1000]], "INSERT", 1000),
            _status(None, [], "INSERT", 1000),
        ]
    )
    async with conn:
        await cur.execute("INSERT INTO t VALUES (1)")
        assert cur._query.finished is True
        assert cur.rowcount == 1000
        await cur.close()

    cur._request.delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_cursor_close_cancels_unfinished_query():
    conn, cur = await _cursor_with_fake_request(
        [
            _status("http://coordinator/v1/statement/q1/1", []),
            _status("http://coordinator/v1/statement/q1/2", [[1]]),
        ]
    )
    async with conn:
        await cur.execute("SELECT x FROM t")
        assert cur._query.finished is False
        await cur.close()

    cur._request.delete.assert_awaited_once_with("http://coordinator/v1/statement/q1/2")


@pytest.mark.parametrize(
    "value,expected",
    [
        (b"", b""),
        (b"hello", b"hello"),
        (b"\xff\xfe\x00\x01", b"\xff\xfe\x00\x01"),
        (bytearray(b"abc"), b"abc"),
        (memoryview(b"xyz"), b"xyz"),
        ("hello", b"hello"),
    ],
)
def test_binary(value, expected):
    result = Binary(value)
    assert isinstance(result, bytes)
    assert result == expected


@pytest.mark.parametrize("value", [1, None, 1.5, [b"a"]])
def test_binary_rejects_non_bytes_non_str(value):
    with pytest.raises(TypeError):
        Binary(value)


@pytest.mark.parametrize(
    "value,expected",
    [
        (b"", "X''"),
        (b"hello", "X'68656c6c6f'"),
        (b"\xca\xfe\xba\xbe", "X'cafebabe'"),
        (bytearray(b"abc"), "X'616263'"),
        (memoryview(b"abc"), "X'616263'"),
    ],
)
def test_format_prepared_param_binary(value, expected):
    cursor = Cursor.__new__(Cursor)
    assert cursor._format_prepared_param(value) == expected
    assert cursor._format_prepared_param(Binary(value)) == expected


# Whole seconds only because TimeFromTicks drops the fractional part.
@pytest.mark.parametrize("ticks", [0, 1, 1735689600, 2147483647])
def test_time_from_ticks(ticks):
    result = TimeFromTicks(ticks)
    assert isinstance(result, datetime.time)
    assert result == datetime.datetime.fromtimestamp(ticks).time()
