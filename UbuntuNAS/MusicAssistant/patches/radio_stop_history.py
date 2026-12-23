"""Snapshot radio listening before stop teardown (MA 2.10.15 and 2.11.1)."""
from pathlib import Path
import py_compile

TARGET = Path('/app/venv/lib/python3.14/site-packages/music_assistant/controllers/player_queues/controller.py')
LOADER = TARGET.with_name('queue_loader.py')

HELPER = '''    async def _record_stopped_radio(self, queue_id: str) -> None:
        """Record attributed radio listening before a device drops its timing/media."""
        queue_data = self._queue_data.get(queue_id)
        if not queue_data or not queue_data.userid:
            return
        queue = queue_data.queue
        if not queue.active or queue.state != PlaybackState.PLAYING:
            return
        item = queue.current_item
        if not item or not item.media_item or item.media_item.media_type != MediaType.RADIO:
            return
        seconds = int(queue.corrected_elapsed_time)
        if seconds < 5 or not item.streamdetails or item.streamdetails.stream_error:
            return
        session = (queue_data.session_id, item.queue_item_id)
        if not queue_data.session_id:
            return
        recorded = getattr(self, "_radio_history_snapshots", {})
        if recorded.get(queue_id) == session:
            return
        try:
            await asyncio.wait_for(self.mass.music.mark_item_played(
                item.media_item,
                fully_played=False,
                seconds_played=seconds,
                is_playing=False,
                userid=getattr(item, "userid", None) or queue_data.userid,
                queue_id=queue_id,
                user_initiated=self._is_user_initiated_play(queue_data, item.media_item),
            ), timeout=5)
            recorded[queue_id] = session
            self._radio_history_snapshots = recorded
        except Exception as err:
            # History failure must never prevent a user stopping their speaker.
            self.logger.warning("Could not record stopped radio history (%s)", type(err).__name__)

'''


def patch_source(source):
    if '    async def _handle_stop(\n' in source:
        return patch_source_211(source)
    start = source.index('    async def _handle_stop(self, queue_id: str) -> None:\n')
    end = source.index('    @handle_play_action\n', start)
    section = source[start:end]
    anchor = '            await self.mass.players._handle_cmd_stop(queue_id)\n'
    if section.count(anchor) != 1 or '_record_stopped_radio' in source:
        raise ValueError('Stop implementation changed; review/remove radio history patch')
    section = section.replace(anchor, '            await self._record_stopped_radio(queue_id)\n' + anchor)
    # Keep the upstream action decorator attached to _handle_stop, not our helper.
    prefix = source[:start]
    decorator = '    @handle_play_action\n'
    if prefix.endswith(decorator):
        prefix = prefix[:-len(decorator)]
        section = decorator + section
    return prefix + HELPER + section + source[end:]


def patch_source_211(source):
    start = source.index('    async def _handle_stop(\n')
    end = source.index('    def _step_to_index(\n', start)
    section = source[start:end]
    anchor = '        session_id = queue_data.session_id\n'
    decorator = '    @handle_play_action(switched_off=SwitchedOffAction.RUN)\n'
    prefix = source[:start]
    if (section.count(anchor) != 1 or '_record_stopped_radio' in source
            or not prefix.endswith(decorator)):
        raise ValueError('2.11 stop lifecycle changed; review radio history patch')
    # Snapshot before fake-pause/native stop clears the device's timing, retaining
    # the upstream decorator, sleep-timer, permission and session teardown logic.
    section = section.replace(anchor, '        await self._record_stopped_radio(queue_id)\n' + anchor)
    return prefix[:-len(decorator)] + HELPER + decorator + section + source[end:]


def patch_loader(source):
    if '        if reset_enqueued:\n' in source:
        anchor = ('        if reset_enqueued:\n'
                  '            self._reset_enqueued_media_items(queue_data)\n')
        types = 'in (MediaType.TRACK, MediaType.ALBUM, MediaType.PLAYLIST, MediaType.ARTIST)'
        if (source.count(anchor) != 1 or source.count(types) != 1
                or '_record_stopped_radio' in source):
            raise ValueError('2.11 enqueue lifecycle changed; review radio history patch')
        source = source.replace(types, 'in (MediaType.TRACK, MediaType.ALBUM, MediaType.PLAYLIST, MediaType.ARTIST, MediaType.RADIO)', 1)
        return source.replace(anchor, '        if reset_enqueued:\n'
                              '            await self._record_stopped_radio(queue_id)\n'
                              '            self._reset_enqueued_media_items(queue_data)\n', 1)
    anchors = (
        '        # save the user requesting the playback (clear it for anonymous playback)\n',
        '        # the request resolved in time, so the queue plays for this user from here on\n',
    )
    matches = [anchor for anchor in anchors if source.count(anchor) == 1]
    types = 'in (MediaType.TRACK, MediaType.ALBUM, MediaType.PLAYLIST, MediaType.ARTIST)'
    if len(matches) != 1 or '_record_stopped_radio' in source:
        raise ValueError('Queue ownership implementation changed; review radio history patch')
    anchor = matches[0]
    if source.count(types) != 1:
        raise ValueError('Enqueued item bookkeeping changed; review radio history patch')
    source = source.replace(types, 'in (MediaType.TRACK, MediaType.ALBUM, MediaType.PLAYLIST, MediaType.ARTIST, MediaType.RADIO)')
    return source.replace(anchor, '        await self._record_stopped_radio(queue_id)\n\n' + anchor)


if __name__ == '__main__':
    TARGET.write_text(patch_source(TARGET.read_text()))
    py_compile.compile(str(TARGET), doraise=True)
    LOADER.write_text(patch_loader(LOADER.read_text()))
    py_compile.compile(str(LOADER), doraise=True)
