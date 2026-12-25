/** Shows how reverse-proxy sign-in is configured in the container environment. */

import { useQuery } from '@tanstack/react-query'

import { getProxyAuthState } from '../../../../lib/api/settingsProxyAuth'

export function ProxyAuthPanel() {
  const { data } = useQuery({ queryKey: ['settings', 'authentication', 'proxy'], queryFn: getProxyAuthState, staleTime: 10_000 })
  if (!data) {
    return null
  }

  const groups = [...data.admin_groups, ...data.user_groups]
  const rows: Array<[string, string]> = [
    ['Trusted proxy addresses', data.trusted_networks.join(', ')],
    ['User header', data.headers.user],
    ['Stable ID header', data.headers.id],
    ['Groups header', data.headers.groups],
    ['Administrator groups', data.admin_groups.join(', ')],
    ['User groups', data.user_groups.join(', ')],
  ]

  return (
    <section className="auth-config-panel auth-proxy-panel">
      <div className="auth-config-heading">
        <div>
          <h3>Reverse proxy sign-in</h3>
          <p>Accept users already signed in by Pangolin, Authelia, Authentik, oauth2-proxy, Cloudflare Access or Tailscale.</p>
        </div>
        <strong>{data.ready ? 'Active' : data.requested ? 'Configuration error' : 'Off'}</strong>
      </div>

      {data.errors.map((error) => <div key={error} className="auth-message danger" translate="no">{error}</div>)}

      {data.ready ? (
        <>
          <dl className="auth-proxy-details">
            {rows.filter(([, value]) => value).map(([label, value]) => (
              <div key={label}><dt>{label}</dt><dd translate="no">{value}</dd></div>
            ))}
          </dl>
          <p>{groups.length > 0 ? 'Roles follow the groups sent by the proxy.' : 'New accounts are regular users. Change their role in Nutify.'}</p>
          <p>{data.required ? 'Requests that do not pass through the proxy are refused.' : 'Local login remains available at /auth/login?local=1.'}</p>
        </>
      ) : (
        <p>Set the <code>PROXY_AUTH_*</code> values in the container environment and restart Nutify. See docker-compose.proxy-auth.yaml.</p>
      )}
      <p>
        <span>Your connection reaches Nutify from</span> <code>{data.peer_address}</code>
        {data.ready ? <> <span>{data.peer_trusted ? '(trusted)' : '(not trusted)'}</span></> : null}
      </p>
    </section>
  )
}
