"""Run from the repository root with python -m unittest discover -s tests."""
import importlib.util
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

import requests


class OutboxTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.config = dict(id=1, server='https://example.invalid', topic='private-topic',
                           use_auth=True, username='account', password='private-password')
        self.lookup = Mock(return_value=self.config)
        self.app = SimpleNamespace(app_context=nullcontext)
        # Import the real sender without starting Nutify or loading production settings.
        root = Path(__file__).resolve().parents[1] / 'nutify/core'
        self.telegram_config = dict(id=1, chat_id='private-chat', bot_token='private-token')
        self.telegram_lookup = Mock(return_value=self.telegram_config)
        modules = {
            'core.settings': SimpleNamespace(INSTANCE_PATH=tmp.name),
            'core.logger': Mock(),
            'core.notifications': Mock(normalize_render_mode=lambda mode: mode or 'text'),
        }
        for name, lookup in (('ntfy', self.lookup), ('telegram', self.telegram_lookup)):
            package = ModuleType('_' + name + '_test')
            package.__path__ = [str(root / 'extranotifs' / name)]
            modules[package.__name__] = package
            modules[package.__name__ + '.db'] = SimpleNamespace(get_config_for_event=lookup)
        self.enterContext(patch.dict(sys.modules, modules))
        spec = importlib.util.spec_from_file_location('outbox', root / 'notifications/outbox.py')
        self.queue = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.queue)
        modules['core.notifications'].outbox = self.queue
        self.sender = importlib.import_module('_ntfy_test.ntfy')
        self.telegram = importlib.import_module('_telegram_test.telegram')
        self.handlers = {'ntfy': self.sender.replay_event, 'telegram': self.telegram.replay_event}
        self.clock = self.enterContext(patch.object(self.queue, 'time'))
        self.clock.time.return_value = 1700000000
        self.post = self.enterContext(patch.object(requests, 'post'))
        self.post.return_value = SimpleNamespace(status_code=200)

    def send(self, event='ONBATT'):
        notifier = self.sender.NtfyNotifier(self.config)
        return self.sender.send_event(notifier, 7, event, 'snapshot', event, 4)

    def advance(self, seconds):
        self.clock.time.return_value += seconds
        return self.queue._drain_one(self.app, self.handlers)

    def test_outage_and_recovery(self):
        self.post.side_effect = requests.ConnectionError('offline')
        self.assertTrue(self.send()['queued'])
        self.assertTrue(self.send('ONLINE')['queued'])
        self.post.assert_called_once()
        self.post.side_effect = None
        self.assertFalse(self.advance(14))
        self.assertTrue(self.advance(1))
        self.assertTrue(self.advance(0))
        self.assertFalse(self.advance(300))
        self.assertEqual([c.kwargs['headers']['Title'] for c in self.post.call_args_list],
                         ['ONBATT', '[Delayed] ONBATT', '[Delayed] ONLINE'])
        self.assertIn('2023-11-14 22:13:20 UTC', self.post.call_args.kwargs['data'])
        self.lookup.assert_called_with('ONLINE', target_id=7, strict=True)

    def test_backoff_and_expiration(self):
        self.post.side_effect = requests.Timeout()
        self.send()
        for delay in (15, 30, 60, 120, 300, 300):
            self.assertFalse(self.advance(delay - 1))
            self.assertTrue(self.advance(1))
        self.assertFalse(self.advance(86400))
        self.assertFalse(self.advance(1))

    def test_transient_http_errors(self):
        for status in (408, 429, 500, 503):
            self.post.return_value = SimpleNamespace(status_code=status, text='', headers={'Retry-After': '65'})
            self.assertTrue(self.send()['queued'])
            self.assertFalse(self.advance(64))
            self.post.return_value = SimpleNamespace(status_code=200)
            self.assertTrue(self.advance(1))

    def test_permanent_errors_and_test_sends(self):
        self.post.return_value = SimpleNamespace(status_code=403, text='', headers={})
        self.assertFalse(self.send()['success'])
        self.post.side_effect = requests.exceptions.SSLError()
        self.assertFalse(self.send()['success'])
        self.post.side_effect = requests.Timeout()
        self.sender.NtfyNotifier(self.config).send_notification('test', 'hello')
        self.assertFalse(self.advance(600))

    def test_route_changed_or_disabled(self):
        for config in (None, dict(self.config, topic='another-topic')):
            self.lookup.return_value = config
            self.post.side_effect = requests.Timeout()
            self.send()
            self.post.reset_mock()
            self.assertTrue(self.advance(15))
            self.post.assert_not_called()

    def test_no_credentials_or_topic_in_database(self):
        self.post.side_effect = requests.Timeout()
        self.send()
        db = (self.directory / 'notification-outbox.sqlite').read_bytes()
        for field in ('topic', 'server', 'password', 'username'):
            self.assertNotIn(self.config[field].encode(), db)

    def test_independent_destinations(self):
        self.post.side_effect = requests.Timeout()
        self.send()
        self.config = dict(self.config, id=2, topic='second')
        self.post.side_effect = None
        self.assertTrue(self.send()['success'])

    def test_abandoned_claim_and_competing_workers(self):
        self.queue._enqueue('ntfy', self.sender._route(self.sender.NtfyNotifier(self.config)),
                            7, 'ONBATT', dict(title='title', body='body', priority=3))
        self.assertFalse(self.advance(self.queue.LEASE - 1))
        self.clock.time.return_value += 1
        with ThreadPoolExecutor(4) as pool:
            outcomes = list(pool.map(lambda _: self.queue._drain_one(self.app, self.handlers), range(4)))
        self.assertEqual(sum(outcomes), 1)
        self.post.assert_called_once()

    def test_idle_worker_does_not_create_database(self):
        self.assertFalse(self.advance(1))
        self.assertFalse(self.queue._path().exists())

    def test_http_date_retry_after(self):
        response = SimpleNamespace(status_code=429, headers={'Retry-After': 'Tue, 14 Nov 2023 22:15:20 GMT'})
        self.assertEqual(self.queue.http_failure(response)['retry_after'], 120)
        response.headers['Retry-After'] = 'bad date'
        self.assertEqual(self.queue.http_failure(response)['retry_after'], 0)

    def test_graphic_failure_replays_text_with_current_credentials(self):
        self.config['render_mode'] = 'graphic'
        self.post.side_effect = requests.Timeout()
        notifier = self.sender.NtfyNotifier(self.config)
        self.sender.send_event(notifier, 7, 'event', 'original snapshot', 'ONBATT', image_bytes=b'PNG')
        self.assertEqual(self.post.call_args.kwargs['data'], b'PNG')
        self.config['password'] = 'rotated'
        self.post.side_effect = None
        self.assertTrue(self.advance(15))
        self.assertIn('original snapshot', self.post.call_args.kwargs['data'])
        self.assertEqual(self.post.call_args.kwargs['auth'], ('account', 'rotated'))

    def test_temporary_route_lookup_failure_keeps_event(self):
        self.post.side_effect = requests.Timeout()
        self.send()
        self.post.reset_mock(side_effect=True)
        self.lookup.side_effect = RuntimeError('database unavailable')
        self.assertTrue(self.advance(15))
        self.post.assert_not_called()
        self.lookup.side_effect = None
        self.assertFalse(self.advance(29))
        self.assertTrue(self.advance(1))
        self.post.assert_called_once()

    def test_strict_settings_lookup_propagates_database_failure(self):
        with patch.dict(sys.modules, {'core.multi_nut.target_scope': Mock()}):
            del sys.modules['_ntfy_test.db']
            db = importlib.import_module('_ntfy_test.db')
            with patch.object(db, 'get_notification_model', side_effect=RuntimeError('offline')):
                self.assertEqual(db.get_notification_settings(), {})
                with self.assertRaises(RuntimeError):
                    db.get_config_for_event('ONBATT', target_id=7, strict=True)

    def send_telegram(self, image=None):
        notifier = self.telegram.TelegramNotifier(self.telegram_config)
        return self.telegram.send_event(notifier, 7, 'On battery', 'snapshot', 'ONBATT', image=image)

    def test_successful_channel_is_not_replayed(self):
        self.post.side_effect = requests.Timeout()
        self.assertTrue(self.send()['queued'])
        self.post.side_effect = None
        self.post.return_value = Mock(status_code=200, json=lambda: {'ok': True})
        self.assertTrue(self.send_telegram()['success'])
        self.assertTrue(self.advance(15))
        self.assertFalse(self.advance(300))
        self.assertEqual(sum('telegram.org' in c.args[0] for c in self.post.call_args_list), 1)

    def test_telegram_rate_limit_and_photo_fallback(self):
        self.post.return_value = Mock(status_code=429, headers={}, text='slow down',
                                      json=lambda: {'parameters': {'retry_after': 60}})
        self.assertTrue(self.send_telegram(image=b'PNG')['queued'])
        self.assertFalse(self.advance(59))
        self.post.return_value = Mock(status_code=200, json=lambda: {'ok': True})
        self.assertTrue(self.advance(1))
        self.assertIn('snapshot', self.post.call_args.kwargs['json']['text'])
        self.assertFalse(self.advance(300))

    def test_telegram_changed_chat_and_secret_storage(self):
        self.post.side_effect = requests.ConnectionError()
        self.assertTrue(self.send_telegram()['queued'])
        data = self.queue._path().read_bytes()
        self.assertNotIn(b'private-token', data)
        self.assertNotIn(b'private-chat', data)
        self.telegram_config['chat_id'] = 'another-chat'
        self.assertTrue(self.advance(15))
        self.post.assert_called_once()

    def test_stale_sender_cannot_delete_reclaimed_event(self):
        row_id = self.queue._enqueue('test', 'route', 7, 'ONLINE', {})
        self.clock.time.return_value += self.queue.LEASE
        row = self.queue._claim()
        self.queue._finish(row_id, 1, {'success': True})
        self.queue._finish(row_id, row['attempt'] + 1, {'retryable': True})
        self.clock.time.return_value += 30
        self.assertEqual(self.queue._claim()['id'], row_id)

    def test_queued_event_gets_first_backoff_when_it_reaches_the_front(self):
        self.post.side_effect = requests.Timeout()
        self.send()
        self.send('ONLINE')
        self.post.side_effect = None
        self.assertTrue(self.advance(15))
        self.post.side_effect = requests.Timeout()
        self.assertTrue(self.advance(0))
        self.assertFalse(self.advance(14))
        self.assertTrue(self.advance(1))

    def test_markdown_v2_timestamp(self):
        self.telegram_config['parse_mode'] = 'MARKDOWNV2'
        self.post.side_effect = requests.Timeout()
        self.send_telegram()
        self.post.side_effect = None
        self.post.return_value = Mock(status_code=200, json=lambda: {'ok': True})
        self.assertTrue(self.advance(15))
        self.assertIn('2023/11/14', self.post.call_args.kwargs['json']['text'])

    def test_telegram_gateway_returns_html(self):
        response = Mock(status_code=502, headers={}, text='Bad gateway')
        response.json.side_effect = ValueError()
        self.post.return_value = response
        self.assertTrue(self.send_telegram()['queued'])
        self.assertTrue(self.advance(15))

    def webhook_setup(self):
        import urllib.request
        from flask import Flask

        self.app = Flask(__name__)
        self.app.CACHE_TIMEZONE = None
        self.enterContext(self.app.app_context())
        package = ModuleType('_webhook_test')
        package.__path__ = [str(Path(__file__).resolve().parents[1] / 'nutify/core/extranotifs/webhook')]
        self.hook_config = dict(id=14, url='http://example.invalid/private', server_name='ups',
                                auth_type='bearer', auth_token='original-secret')
        self.hooks = Mock(return_value=[self.hook_config])
        sys.modules.update({'_webhook_test': package, 'core.notifications.cards': Mock(),
                            '_webhook_test.db': SimpleNamespace(get_enabled_configs_for_event=self.hooks)})
        self.webhook = importlib.import_module('_webhook_test.webhook')
        self.handlers['webhook'] = self.webhook.replay_event
        self.open = self.enterContext(patch.object(urllib.request, 'urlopen'))
        self.open.return_value = Mock(getcode=lambda: 204, read=lambda: b'')

    def send_hook(self):
        return self.webhook.send_event(self.hook_config, 7, 'ONBATT',
                                       {'server_name': 'ups', 'message_text': 'snapshot'})

    def test_webhook_http_retry_after_and_token_rotation(self):
        from urllib.error import HTTPError

        self.webhook_setup()
        self.open.side_effect = HTTPError(self.hook_config['url'], 503, 'offline', {'Retry-After': '65'}, None)
        self.assertTrue(self.send_hook()['queued'])
        snapshot = self.queue._path().read_bytes()
        self.assertNotIn(b'original-secret', snapshot)
        self.assertNotIn(b'example.invalid', snapshot)
        self.hook_config['auth_token'] = 'updated'
        self.open.side_effect = None
        self.assertFalse(self.advance(64))
        self.assertTrue(self.advance(1))
        self.assertEqual(self.open.call_args.args[0].get_header('Authorization'), 'Bearer updated')
        self.assertIn(b'snapshot', self.open.call_args.kwargs['data'])
        self.assertFalse(self.advance(600))

    def test_webhook_no_retry_on_forbidden_or_tls_error(self):
        import ssl
        from urllib.error import HTTPError, URLError

        self.webhook_setup()
        for error in (HTTPError(self.hook_config['url'], 403, 'denied', {}, None),
                      URLError(ssl.SSLError('invalid certificate'))):
            self.open.side_effect = error
            self.assertFalse(self.send_hook()['success'])
            self.assertFalse(self.advance(30))

    def test_webhook_url_change(self):
        from urllib.error import URLError

        self.webhook_setup()
        self.open.side_effect = URLError(ConnectionRefusedError())
        self.assertTrue(self.send_hook()['queued'])
        self.hook_config['url'] += '/changed'
        self.assertTrue(self.advance(15))
        self.open.assert_called_once()

    def mail_setup(self):
        from flask import Flask

        self.app = Flask(__name__)
        self.enterContext(self.app.app_context())
        package = ModuleType('_mail_test.provider')
        package.__path__ = [str(Path(__file__).resolve().parents[1] / 'nutify/core/mail')]
        sys.modules.update({
            '_mail_test': ModuleType('_mail_test'), '_mail_test.provider': package,
            '_mail_test.db.ups': Mock(), '_mail_test.logger': Mock(),
            '_mail_test.settings': Mock(), '_mail_test.provider.provider': Mock(),
            '_mail_test.provider.mime_message_builder': Mock(), 'core.settings.settings': Mock(),
            'core.multi_nut.target_scope': Mock(), 'core.multi_nut.storage': Mock(),
            'core.multi_nut.storage_snapshots': Mock(),
        })
        self.mail = importlib.import_module('_mail_test.provider.mail')
        self.handlers['mail'] = self.mail.replay_event
        self.mail.render_mail_text_from_card = lambda card: 'saved reading'
        self.config_mail = SimpleNamespace(id=1, smtp_server='smtp.invalid', smtp_port=587,
                                           from_email='sender@example.org', username='sender',
                                           password='smtp-secret', provider='', tls=True, tls_starttls=True,
                                           enabled=True, to_email='one@example.org,two@example.org')
        self.mail.get_notification_settings_model = Mock()
        self.mail.get_mail_config_model = Mock()
        query = Mock()
        query.filter.return_value.first.return_value = SimpleNamespace(enabled=True, id_email=1)
        self.mail.scoped_notification_query = Mock(return_value=(query, 7))
        self.mail.scoped_mail_query = Mock(return_value=(Mock(), None))
        self.mail._selected_config = Mock(return_value=self.config_mail)
        self.smtp = self.enterContext(patch.object(self.mail, 'send_email'))

    def send_mail(self):
        return self.mail._deliver_mail(self.config_mail, {}, 7, 'ONBATT', self.config_mail.to_email,
                                       'UPS on battery', '<p>live</p>', {})

    def test_mail_retries_only_failed_recipient(self):
        self.mail_setup()
        self.smtp.side_effect = [(True, 'ok'), (False, self.mail.TemporaryMailError('offline')), (True, 'ok')]
        self.assertFalse(self.send_mail()[0])
        data = self.queue._path().read_bytes()
        self.assertNotIn(b'@example.org', data)
        self.assertNotIn(b'smtp-secret', data)
        self.config_mail.password = 'rotated'
        self.assertTrue(self.advance(15))
        self.assertEqual([c.args[0][0] for c in self.smtp.call_args_list],
                         ['one@example.org', 'two@example.org', 'two@example.org'])
        self.assertEqual(self.smtp.call_args.args[3]['password'], 'rotated')
        self.assertIn('saved reading', self.smtp.call_args.args[2])
        self.assertFalse(self.advance(300))

    def test_mail_permanent_failure_and_recipient_removal(self):
        self.mail_setup()
        self.smtp.side_effect = [(False, 'permanent'), (False, self.mail.TemporaryMailError('offline'))]
        self.send_mail()
        self.config_mail.to_email = 'one@example.org'
        self.assertTrue(self.advance(15))
        self.assertFalse(self.advance(600))
        self.assertEqual(self.smtp.call_count, 2)
