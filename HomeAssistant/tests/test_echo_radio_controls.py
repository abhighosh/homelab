from pathlib import Path
import unittest
import yaml
from jinja2 import Environment

ROOT=Path(__file__).parents[1]

class RadioControlTests(unittest.TestCase):
    def test_mix_only_available_for_seedable_queue(self):
        package=yaml.safe_load((ROOT/'packages/echo_media_selector.yaml').read_text())
        template=next(x['state'] for x in package['template'][0]['binary_sensor'] if x['name']=='Echo autoplay available')
        for seed,expected in [('', 'False'),('library://album/1','True'),('spotify://playlist/1','True')]:
            data={'input_text.echo_music_last_item':'library://item/1','input_select.echo_media_player':'Kitchen'}
            output=Environment().from_string(template).render(states=lambda e:data.get(e,''),
                state_attr=lambda e,a: {'queue':{'mix_seed':seed, 'autoplay_enabled':False}} if a=='queues' else 'queue').strip()
            self.assertEqual(output,expected)

    def test_backend_rejects_radio_mix_before_playback_or_preparation(self):
        package=yaml.safe_load((ROOT/'packages/echo_recent_music.yaml').read_text())
        sequence=package['script']['echo_play_recent_music']['sequence']
        guard=next((i,x) for i,x in enumerate(sequence) if 'then' in x and
                   any(t.get('stop')=='Radio stations cannot seed an endless mix' for t in x['then']))
        index,guard=guard
        template=guard['if'][0]['value_template']
        self.assertEqual(Environment().from_string(template).render(mix=True,chosen_item={'type':'radio'}).strip(),'True')
        self.assertEqual(Environment().from_string(template).render(mix=False,chosen_item={'type':'radio'}).strip(),'False')
        for i,step in enumerate(sequence):
            if step.get('action')=='music_assistant.play_media':self.assertGreater(i,index)

    def test_autoplay_has_no_playback_interruption_confirmation(self):
        class Loader(yaml.SafeLoader):pass
        Loader.add_constructor('!include',lambda loader,node:loader.construct_scalar(node))
        config=yaml.load((ROOT/'config/echo-dashboard.yaml').read_text(),Loader=Loader)
        found=[]
        def walk(value):
            if isinstance(value,dict):
                if value.get('name')=='Autoplay':found.append(value)
                for item in value.values():walk(item)
            elif isinstance(value,list):
                for item in value:walk(item)
        walk(config)
        self.assertEqual(len(found),1)
        self.assertNotIn('confirmation',found[0]['tap_action'])
        self.assertEqual(found[0]['tap_action']['target']['entity_id'],'script.echo_start_queue_mix')

    def test_legacy_mix_explanation_does_not_call_it_live_radio(self):
        class Loader(yaml.SafeLoader):pass
        Loader.add_constructor('!include',lambda loader,node:loader.construct_scalar(node))
        config=yaml.load((ROOT/'config/echo-dashboard.yaml').read_text(),Loader=Loader)
        found=[]
        def walk(value):
            if isinstance(value,dict):
                if isinstance(value.get('card'),dict) and value['card'].get('name')=='Existing endless mix':found.append(value)
                for item in value.values():walk(item)
            elif isinstance(value,list):
                for item in value:walk(item)
        walk(config)
        self.assertEqual(len(found),1)
        self.assertIn({'entity':'sensor.echo_shuffle_mode','state':'Mix — shuffle locked'},found[0]['conditions'])
        text=found[0]['card']['tap_action']['confirmation']['text']
        self.assertNotIn('radio',text.lower())
        self.assertIn('Play selection',text)

if __name__=='__main__':unittest.main()
