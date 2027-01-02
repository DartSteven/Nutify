/** Telegram settings on top of the shared provider section. */

import { useProviderSection, type ProviderConfig } from '../shared/useProviderSection'

type TelegramConfig = ProviderConfig & {
  display_name: string
  parse_mode: string
  disable_web_preview: boolean
  render_mode: string
}

type TelegramForm = {
  id: number | null
  name: string
  botToken: string
  chatId: string
  messageFormat: string
  disableWebPreview: boolean
}

export const TELEGRAM_MESSAGE_FORMATS = [
  { value: 'graphic_html', label: 'Graphic Card (HTML)', renderMode: 'graphic', parseMode: 'HTML' },
  { value: 'text_plain', label: 'Text (Plain)', renderMode: 'text', parseMode: 'NONE' },
  { value: 'text_markdown', label: 'Text (Markdown)', renderMode: 'text', parseMode: 'MARKDOWN' },
  { value: 'text_markdownv2', label: 'Text (MarkdownV2)', renderMode: 'text', parseMode: 'MARKDOWNV2' },
]
const [GRAPHIC_FORMAT, PLAIN_FORMAT] = TELEGRAM_MESSAGE_FORMATS

const DEFAULT_FORM: TelegramForm = {
  id: null,
  name: 'Telegram',
  botToken: '',
  chatId: '',
  messageFormat: GRAPHIC_FORMAT.value,
  disableWebPreview: false,
}

export function messageFormatOf(config: TelegramConfig) {
  if (config.render_mode !== 'text') {
    return GRAPHIC_FORMAT
  }
  return (
    TELEGRAM_MESSAGE_FORMATS.find(
      (format) => format.renderMode === 'text' && format.parseMode === config.parse_mode.toUpperCase(),
    ) ?? PLAIN_FORMAT
  )
}

export function useTelegramSectionController() {
  return useProviderSection<TelegramConfig, TelegramForm>({
    channel: 'telegram',
    label: 'Telegram',
    defaultForm: DEFAULT_FORM,
    parseConfig: (row) => ({
      display_name: String(row.display_name ?? 'Telegram'),
      parse_mode: String(row.parse_mode ?? 'HTML'),
      disable_web_preview: Boolean(row.disable_web_preview),
      render_mode: String(row.render_mode ?? 'graphic'),
    }),
    toForm: (config) => ({
      id: config.id,
      name: config.display_name,
      botToken: '',
      chatId: '',
      messageFormat: messageFormatOf(config).value,
      disableWebPreview: config.disable_web_preview,
    }),
    toPayload: (form) => {
      const format = TELEGRAM_MESSAGE_FORMATS.find(({ value }) => value === form.messageFormat) ?? GRAPHIC_FORMAT
      return {
        name: form.name,
        bot_token: form.botToken,
        chat_id: form.chatId,
        parse_mode: format.parseMode,
        disable_web_preview: form.disableWebPreview,
        render_mode: format.renderMode,
      }
    },
    validate: (form) => {
      if (form.id !== null) {
        return null
      }
      if (!form.botToken.trim()) {
        return 'Please enter a bot token'
      }
      return form.chatId.trim() ? null : 'Please enter a chat ID'
    },
    optionLabel: (config) => config.display_name,
  })
}
