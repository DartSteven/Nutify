/**
 * Auth.
 *
 * Frontend module used by Nutify React UI flows and state management.
 */

import { z } from 'zod'

import { requestJson } from './client'

const oidcConfigSchema = z.object({
  enabled: z.boolean(),
  configuration_error: z.boolean().optional().default(false),
  auto_redirect: z.boolean().optional().default(false),
  login_url: z.string(),
  provider_name: z.string(),
  button_label: z.string(),
})
export type OidcConfig = z.infer<typeof oidcConfigSchema>

export async function getOidcConfig(): Promise<OidcConfig> {
  try {
    return await requestJson('/auth/api/oidc', oidcConfigSchema)
  } catch {
    return {
      enabled: false,
      configuration_error: false,
      auto_redirect: false,
      login_url: '/auth/oidc/login',
      provider_name: 'SSO',
      button_label: 'Sign in with SSO',
    }
  }
}

export async function login(username: string, password: string): Promise<void> {
  await requestJson(
    '/auth/api/login',
    z.object({ success: z.boolean() }).passthrough(),
    {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    },
  )
}

export async function forgotPassword(
  username: string,
  newPassword: string,
  confirmPassword: string,
  recoveryKey: string,
): Promise<void> {
  await requestJson(
    '/auth/api/forgot-password',
    z.object({ success: z.boolean().optional() }).passthrough(),
    {
      method: 'POST',
      body: JSON.stringify({
        username,
        new_password: newPassword,
        confirm_password: confirmPassword,
        recovery_key: recoveryKey,
      }),
    },
  )
}

/** Ends the session and returns the address to open next. */
export async function logout(): Promise<string> {
  const result = await requestJson(
    '/auth/api/logout',
    z.object({ success: z.boolean(), redirect_url: z.string().optional() }).passthrough(),
    {
      method: 'POST',
      body: JSON.stringify({}),
    },
  )
  return result.redirect_url || '/auth/login'
}

export async function setupAdmin(username: string, password: string, confirmPassword: string): Promise<void> {
  const params = new URLSearchParams({
    username,
    password,
    confirm_password: confirmPassword,
  })

  const response = await fetch('/auth/setup', {
    method: 'POST',
    credentials: 'same-origin',
    headers: {
      'Content-Type': 'application/x-www-form-urlencoded',
    },
    body: params.toString(),
  })

  if (!response.ok) {
    throw new Error(`Setup failed with HTTP ${response.status}`)
  }
}
