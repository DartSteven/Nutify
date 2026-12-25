/** Read-only state of the sign-in through a reverse proxy. */

import { z } from 'zod'

import { requestJson } from './client'

const proxyAuthSchema = z.object({
  requested: z.boolean(),
  ready: z.boolean(),
  errors: z.array(z.string()),
  preset: z.string(),
  trusted_networks: z.array(z.string()),
  headers: z.object({ user: z.string(), id: z.string(), email: z.string(), groups: z.string() }),
  admin_groups: z.array(z.string()),
  user_groups: z.array(z.string()),
  allow_all_users: z.boolean(),
  auto_provision: z.boolean(),
  required: z.boolean(),
  logout_url: z.string(),
  peer_address: z.string(),
  peer_trusted: z.boolean(),
})

export type ProxyAuthState = z.infer<typeof proxyAuthSchema>

export async function getProxyAuthState(): Promise<ProxyAuthState> {
  const result = await requestJson('/auth/api/admin/proxy', z.object({ success: z.boolean(), data: proxyAuthSchema }))
  return result.data
}
