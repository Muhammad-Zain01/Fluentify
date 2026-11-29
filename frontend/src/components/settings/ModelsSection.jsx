import { Alert, Button, Flex, Segmented, theme } from 'antd'
import { LLM_PROVIDER_IDS, providerName, providerOptions } from '../../features/settings/aiSettings'
import { useProviderModels } from '../../features/settings/useProviderModels'
import Caption from '../Caption'
import ModelField from './ModelField'
import { SettingsGroup, SettingsRow } from './SettingsGroup'

export default function ModelsSection({ ai, save, mobile, onOpenKeys }) {
  const { token } = theme.useToken()
  const { preferences, keys, searchByMeaningAvailable } = ai.settings
  const provider = preferences.llmProvider
  const { models, loading, error } = useProviderModels(provider, 'llm', keys[provider]?.hint ?? '')

  return <Flex vertical gap={token.marginLG}>
    <SettingsGroup id="settings-ai-model" title="Language model">
      <SettingsRow key="provider" id="setting-llm-provider" label="Provider" description="Which service writes the tutor’s replies and checks your English." stacked>
        <Segmented block vertical={mobile} value={provider} disabled={ai.saving} options={providerOptions(LLM_PROVIDER_IDS, keys, provider)}
          onChange={llmProvider => save({ llmProvider })} aria-labelledby="setting-llm-provider" />
        <Caption>A provider turns on once its key is saved. <Button type="link" size="small" className="settings-inline-link" onClick={onOpenKeys}>Manage API keys</Button></Caption>
      </SettingsRow>
      <SettingsRow key="chat" id="setting-chat-model" label="Tutor model" description="Speaks with you, scores your English during sessions and writes your personal lessons.">
        <ModelField value={preferences.chatModel} models={models} loading={loading} disabled={ai.saving}
          onSave={chatModel => save({ chatModel })} aria-labelledby="setting-chat-model" />
      </SettingsRow>
      <SettingsRow key="helper" id="setting-helper-model" label="Background model" description="Writes progress reports, suggests words and checks lesson goals. A smaller model costs less.">
        <ModelField value={preferences.helperModel} models={models} loading={loading} disabled={ai.saving}
          onSave={helperModel => save({ helperModel })} aria-labelledby="setting-helper-model" />
      </SettingsRow>
    </SettingsGroup>
    {error && <Alert type="warning" showIcon title={error} />}
    {!searchByMeaningAvailable && <Alert type="info" showIcon title="Word suggestions and memory recall are off"
      description={`They search by meaning, which needs an OpenAI or OpenRouter key${provider === 'anthropic' ? ' because Anthropic has no embedding models' : ''}.`}
      action={<Button size="small" onClick={onOpenKeys}>Add a key</Button>} />}
    <Caption>Changes apply from the next reply. {providerName(provider)} bills your own account for what you use.</Caption>
  </Flex>
}
