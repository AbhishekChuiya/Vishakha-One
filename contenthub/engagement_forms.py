"""Content Manager forms for polls, surveys and quizzes (the activity and its questions)."""
from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory
from django.utils import timezone

from .manager_forms import FriendlyForm
from .models import Activity, ActivityOption, ActivityQuestion

MAX_OPTIONS = 8


class ActivityForm(FriendlyForm):
    class Meta:
        model = Activity
        fields = ('title', 'kind', 'summary', 'anonymous', 'results_visibility', 'show_correct_answers', 'closes_at',
                  'title_hi', 'summary_hi', 'is_published', 'published_at', 'display_order')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        f = self.fields['closes_at']
        f.widget = forms.DateTimeInput(attrs={'type': 'datetime-local', 'class': 'cm-input'}, format='%Y-%m-%dT%H:%M')
        f.input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S']
        if self.instance and self.instance.pk and self.instance.closes_at:
            f.initial = timezone.localtime(self.instance.closes_at).strftime('%Y-%m-%dT%H:%M')
        self.fields['title'].label = 'Title (what employees see)'
        self.fields['summary'].label = 'Short description'
        self.fields['kind'].help_text = 'Poll: one or a few quick questions. Survey: longer feedback, can include written answers. Quiz: has right answers and a score.'
        self.fields['closes_at'].label = 'Closes on (optional)'

    def clean(self):
        data = super().clean()
        if data.get('kind') == 'quiz':
            data['anonymous'] = False               # quiz results are per person
        closes, opens = data.get('closes_at'), data.get('published_at')
        if closes and opens and closes <= opens:
            self.add_error('closes_at', 'It must close after it opens.')
        return data


class QuestionForm(forms.ModelForm):
    options_text = forms.CharField(label='Answer options (one per line)', required=False,
                                   widget=forms.Textarea(attrs={'rows': 4, 'class': 'cm-input', 'placeholder': 'Monday\nFriday\nAny day'}))
    correct = forms.IntegerField(label='Right answer (quizzes): the option number', required=False, min_value=1,
                                 widget=forms.NumberInput(attrs={'class': 'cm-input', 'placeholder': 'e.g. 2'}))

    class Meta:
        model = ActivityQuestion
        fields = ('text', 'qtype')
        widgets = {'text': forms.TextInput(attrs={'class': 'cm-input', 'placeholder': 'Type the question'}),
                   'qtype': forms.Select(attrs={'class': 'cm-input'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['text'].label = 'Question'
        self.fields['qtype'].label = 'Answer type'
        if self.instance.pk:
            opts = list(self.instance.options.all())
            self.initial['options_text'] = '\n'.join(o.text for o in opts)
            for i, o in enumerate(opts, start=1):
                if o.is_correct:
                    self.initial['correct'] = i
        self.option_lines = []

    def lines(self):
        raw = (self.cleaned_data.get('options_text') or '').splitlines()
        seen, out = set(), []
        for line in raw:
            t = ' '.join(line.split())[:200]
            if t and t.lower() not in seen:
                seen.add(t.lower()); out.append(t)
        return out

    def clean(self):
        data = super().clean()
        if self.cleaned_data.get('DELETE') or not data.get('text'):
            return data
        if data.get('qtype') == 'choice':
            lines = self.lines()
            if len(lines) < 2:
                self.add_error('options_text', 'Give at least two different options, one per line.')
            elif len(lines) > MAX_OPTIONS:
                self.add_error('options_text', f'Use at most {MAX_OPTIONS} options.')
            elif data.get('correct') and data['correct'] > len(lines):
                self.add_error('correct', f'There are only {len(lines)} options.')
            self.option_lines = lines
        return data

    def save(self, commit=True):
        obj = super().save(commit=False)
        try:
            obj.order = int(self.prefix.rsplit('-', 1)[-1])
        except (ValueError, AttributeError):
            obj.order = 0
        if commit:
            obj.save()
            self._save_options(obj)
        else:
            old_save_m2m = self.save_m2m
            def save_m2m():
                old_save_m2m()
                self._save_options(obj)
            self.save_m2m = save_m2m
        return obj

    def _save_options(self, obj):
        obj.options.all().delete()
        if obj.qtype != 'choice':
            return
        correct = self.cleaned_data.get('correct')
        for i, text in enumerate(self.option_lines or self.lines(), start=1):
            ActivityOption.objects.create(question=obj, text=text, is_correct=(correct == i), order=i)


class BaseQuestionFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        live = [f for f in self.forms if f.cleaned_data and not f.cleaned_data.get('DELETE') and f.cleaned_data.get('text')]
        if not live:
            raise forms.ValidationError('Add at least one question.')


def make_formset(data, files=None, instance=None):
    FormSet = inlineformset_factory(Activity, ActivityQuestion, form=QuestionForm, formset=BaseQuestionFormSet,
                                    extra=8, can_delete=True, max_num=40)
    return FormSet(data, files, instance=instance, prefix='q')


def cross_validate(form, formset):
    """Quizzes need a right answer for every pick-one question."""
    if form.cleaned_data.get('kind') != 'quiz' or formset is None:
        return
    for f in formset.forms:
        cd = getattr(f, 'cleaned_data', None) or {}
        if cd.get('text') and not cd.get('DELETE') and cd.get('qtype') == 'choice' and not cd.get('correct'):
            f.add_error('correct', 'A quiz question needs its right answer (the option number).')
