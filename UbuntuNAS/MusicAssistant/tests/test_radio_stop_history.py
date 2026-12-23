import asyncio
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, Mock

spec = importlib.util.spec_from_file_location('radio_stop_history', Path(__file__).parents[1] / 'patches/radio_stop_history.py')
patch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patch)
scope = {'PlaybackState': NS(PLAYING='playing'), 'MediaType': NS(RADIO='radio'), 'asyncio': asyncio}
exec('class Tracker:\n' + patch.HELPER, scope)


class HistoryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tracker = scope['Tracker']()
        self.media = NS(media_type='radio')
        self.item = NS(media_item=self.media, streamdetails=NS(stream_error=False), queue_item_id='radio-item')
        self.queue = NS(active=True, state='playing', current_item=self.item, corrected_elapsed_time=83)
        self.data = NS(userid='echo-panels-id', queue=self.queue, session_id='radio-session')
        self.tracker._queue_data = {'echo': self.data}
        self.writer = AsyncMock()
        self.tracker.mass = NS(music=NS(mark_item_played=self.writer))
        self.tracker._is_user_initiated_play = lambda data, item: True
        self.tracker.logger = Mock()

    async def test_records_native_history_with_original_account_and_listening_time(self):
        await self.tracker._record_stopped_radio('echo')
        self.writer.assert_awaited_once_with(self.media, fully_played=False, seconds_played=83,
            is_playing=False, userid='echo-panels-id', queue_id='echo', user_initiated=True)

    async def test_failed_short_unattributed_and_nonradio_sessions_are_not_recorded(self):
        cases = [(self.data, 'userid', None), (self.queue, 'active', False),
                 (self.queue, 'state', 'idle'), (self.queue, 'corrected_elapsed_time', 4),
                 (self.item.streamdetails, 'stream_error', True),
                 (self.media, 'media_type', 'track'), (self.item, 'streamdetails', None)]
        for obj, field, value in cases:
            original = getattr(obj, field); setattr(obj, field, value)
            await self.tracker._record_stopped_radio('echo')
            self.writer.assert_not_awaited()
            setattr(obj, field, original)

    async def test_one_snapshot_per_session_survives_queue_owner_change(self):
        await self.tracker._record_stopped_radio('echo')
        self.data.userid = 'different-user'
        await self.tracker._record_stopped_radio('echo')
        self.writer.assert_awaited_once()
        self.assertEqual(self.writer.call_args.kwargs['userid'], 'echo-panels-id')
        self.data.session_id = 'new-session'
        await self.tracker._record_stopped_radio('echo')
        self.assertEqual(self.writer.await_count, 2)

    async def test_snapshot_prefers_current_item_owner_on_newer_server(self):
        self.item.userid = 'original-item-owner'
        self.data.userid = 'next-queue-owner'
        await self.tracker._record_stopped_radio('echo')
        self.assertEqual(self.writer.call_args.kwargs['userid'], 'original-item-owner')

    def test_211_stop_keeps_action_decorator_and_snapshots_before_teardown(self):
        decorator = '    @handle_play_action(switched_off=SwitchedOffAction.RUN)\n'
        source = (decorator + '    async def _handle_stop(\n'
                  '        self, queue_id: str, keep_sleep_timer: bool = False, pause: bool = False\n'
                  '    ) -> None:\n'
                  '        session_id = queue_data.session_id\n'
                  '        await self.mass.players._handle_cmd_stop(queue_id)\n'
                  '        self._end_session(queue_data, session_id)\n'
                  '    def _step_to_index(\nnext_method\n')
        result = patch.patch_source(source)
        self.assertIn(decorator + '    async def _handle_stop(', result)
        self.assertNotIn(decorator + '    async def _record_stopped_radio', result)
        stop = result[result.index('    async def _handle_stop('):]
        self.assertLess(stop.index('await self._record_stopped_radio'), stop.index('session_id ='))
        with self.assertRaises(ValueError): patch.patch_source(result)
        with self.assertRaises(ValueError): patch.patch_source(source.replace(decorator, ''))

    def test_211_loader_snapshots_before_replacing_explicit_radio_bookkeeping(self):
        source = ('in (MediaType.TRACK, MediaType.ALBUM, MediaType.PLAYLIST, MediaType.ARTIST)\n'
                  '        if reset_enqueued:\n'
                  '            self._reset_enqueued_media_items(queue_data)\n'
                  '        queue_data.enqueued_media_items.extend(enqueued_items)\n')
        result = patch.patch_loader(source)
        self.assertLess(result.index('await self._record_stopped_radio'),
                        result.index('self._reset_enqueued_media_items'))
        self.assertIn('MediaType.ARTIST, MediaType.RADIO)', result)
        with self.assertRaises(ValueError): patch.patch_loader(result)

    def test_loader_snapshots_before_overwriting_owner(self):
        source = ('        # save the user requesting the playback (clear it for anonymous playback)\n'
                  '        playback_user = get_current_user()\n'
                  '        queue_data.userid = playback_user.user_id\n'
                  'in (MediaType.TRACK, MediaType.ALBUM, MediaType.PLAYLIST, MediaType.ARTIST)\n')
        result = patch.patch_loader(source)
        self.assertLess(result.index('await self._record_stopped_radio'), result.index('queue_data.userid ='))
        self.assertIn('MediaType.ARTIST, MediaType.RADIO)', result)
        with self.assertRaises(ValueError): patch.patch_loader(result)

    async def test_history_failure_does_not_block_stop(self):
        self.writer.side_effect = RuntimeError('do not expose upstream request')
        await self.tracker._record_stopped_radio('echo')
        self.tracker.logger.warning.assert_called_once()
        self.assertNotIn('do not expose', str(self.tracker.logger.warning.call_args))

    def test_new_loader_snapshots_before_resolved_owner_reassignment(self):
        source = ('in (MediaType.TRACK, MediaType.ALBUM, MediaType.PLAYLIST, MediaType.ARTIST)\n'
                  '        # the request resolved in time, so the queue plays for this user from here on\n'
                  '        queue_data.userid = playback_userid\n')
        result = patch.patch_loader(source)
        self.assertLess(result.index('await self._record_stopped_radio'), result.index('queue_data.userid ='))
        self.assertIn('MediaType.ARTIST, MediaType.RADIO)', result)
        with self.assertRaises(ValueError): patch.patch_loader(result)

    def test_stop_action_decorator_stays_on_stop_not_history_helper(self):
        source = ('    @handle_play_action\n'
                  '    async def _handle_stop(self, queue_id: str) -> None:\n'
                  '            await self.mass.players._handle_cmd_stop(queue_id)\n'
                  '    @handle_play_action\nnext_method\n')
        result = patch.patch_source(source)
        self.assertIn('    @handle_play_action\n    async def _handle_stop', result)
        self.assertNotIn('    @handle_play_action\n    async def _record_stopped_radio', result)

    def test_patch_precedes_device_teardown_and_rejects_changed_source(self):
        source = ('    async def _handle_stop(self, queue_id: str) -> None:\n'
                  '            await self.mass.players._handle_cmd_stop(queue_id)\n'
                  '    @handle_play_action\nnext_method\n')
        result = patch.patch_source(source)
        stop_section = result[result.index('    async def _handle_stop'):]
        self.assertLess(stop_section.index('await self._record_stopped_radio'),
                        stop_section.index('await self.mass.players._handle_cmd_stop'))
        with self.assertRaises(ValueError): patch.patch_source(result)


if __name__ == '__main__': unittest.main()
