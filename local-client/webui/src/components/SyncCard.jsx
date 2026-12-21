import { useEffect, useState } from 'react'
import {
  apiError, clearSyncPassword, getSyncPeers, getSyncStatus, pullSync, pushSync, setSyncPassword,
} from '../api'
import { t, tf } from '../i18n'
import Icon from './Icon.jsx'
import {
  Badge, Button, Card, CardHeader, ConfirmDialog, Field, Input, Skeleton, useToast,
} from '../ui'

function tempoRelativo(iso) {
  if (!iso) return t('nunca')
  const ms = Date.now() - new Date(iso).getTime()
  if (!Number.isFinite(ms)) return iso
  const min = Math.max(0, Math.floor(ms / 60000))
  if (min < 1) return t('agora mesmo')
  if (min < 60) return tf('há {n} min', { n: min })
  const horas = Math.floor(min / 60)
  if (horas < 24) return tf('há {n} h', { n: horas })
  return tf('há {n} d', { n: Math.floor(horas / 24) })
}

// Sincronização na rede: o maestro (workspace ativo) espelhado entre PCs da
// mesma rede, com descoberta UDP, senha por computador e backup automático.
export default function SyncCard() {
  const [status, setStatus] = useState(null)
  const [peers, setPeers] = useState([])
  const [senhaLocal, setSenhaLocal] = useState('')
  const [senhas, setSenhas] = useState({})
  const [salvandoSenha, setSalvandoSenha] = useState(false)
  const [erro, setErro] = useState('')
  const [confirm, setConfirm] = useState(null)
  const [executando, setExecutando] = useState(false)
  const toast = useToast()

  const load = () =>
    Promise.all([getSyncStatus(), getSyncPeers()])
      .then(([st, pp]) => {
        setStatus(st)
        setPeers(pp?.peers || [])
        setErro('')
      })
      .catch((e) => setErro(apiError(e)))

  useEffect(() => {
    load()
    const id = setInterval(load, 5000)
    return () => clearInterval(id)
  }, [])

  const definirSenha = async () => {
    if (senhaLocal.trim().length < 4) {
      setErro(t('A senha deve ter pelo menos 4 caracteres.'))
      return
    }
    setSalvandoSenha(true)
    setErro('')
    try {
      const st = await setSyncPassword(senhaLocal)
      setStatus(st)
      setSenhaLocal('')
      toast?.({ title: t('Senha de sincronização definida.'), tone: 'success' })
    } catch (e) {
      setErro(apiError(e))
    } finally {
      setSalvandoSenha(false)
    }
  }

  const removerSenha = async () => {
    setErro('')
    try {
      const st = await clearSyncPassword()
      setStatus(st)
      toast?.({ title: t('Senha de sincronização removida.'), tone: 'success' })
    } catch (e) {
      setErro(apiError(e))
    }
  }

  const executar = async () => {
    if (!confirm) return
    const { peer, acao } = confirm
    const pwd = (senhas[peer.id] || '').trim()
    if (!pwd) {
      setErro(t('Digite a senha definida no computador remoto.'))
      return
    }
    setExecutando(true)
    setErro('')
    try {
      const r = acao === 'pull'
        ? await pullSync({ peerId: peer.id, password: pwd })
        : await pushSync({ peerId: peer.id, password: pwd })
      setConfirm(null)
      setSenhas((atual) => ({ ...atual, [peer.id]: '' }))
      toast?.({
        title: acao === 'pull'
          ? tf('Dados puxados de {nome}.', { nome: peer.name })
          : tf('Dados enviados para {nome}.', { nome: peer.name }),
        description: tf('Backup automático: {file}', { file: r.backup || '—' }),
        tone: 'success',
      })
      load()
    } catch (e) {
      toast?.({ title: apiError(e), tone: 'danger' })
    } finally {
      setExecutando(false)
    }
  }

  return (
    <Card>
      <CardHeader
        title={(
          <span className="inline-flex items-center gap-2">
            <Icon name="folder" size={14} />
            {t('Sincronização na rede')}
          </span>
        )}
        description={t('Espelhe o maestro (workspace ativo) com computadores na mesma rede. Um pode fornecer dados ao outro; antes de substituir, um backup automático é criado.')}
      />
      {erro && (
        <div role="alert" className="mt-3 rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm text-danger">
          {erro}
        </div>
      )}
      {!status ? (
        <Skeleton w="w-2/3" h="h-9" />
      ) : (
        <div className="mt-3 space-y-4">
          <div className="space-y-1.5 rounded-md border border-border bg-surface-2 px-3 py-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold text-fg">{status.name}</span>
              <Badge variant={status.hasPassword ? 'success' : 'warning'}>
                {status.hasPassword ? t('Pronto para sincronizar') : t('Sem senha')}
              </Badge>
              <span className="ml-auto text-xs text-fg-muted">{tf('Porta {p}', { p: status.syncPort })}</span>
            </div>
            <p className="text-xs text-fg-muted">
              {tf('Workspace ativo: {nome}', { nome: status.workspace?.name || status.workspace?.id || '—' })}
              {' · '}
              {tf('Dados atualizados {quando}', { quando: tempoRelativo(status.updatedAt) })}
            </p>
            <p className="text-xs text-fg-muted">
              {status.lastSyncAt
                ? tf('Último sync com {nome} ({dir}) {quando}', {
                    nome: status.lastPeerName || '—',
                    dir: status.lastDirection === 'push' ? t('enviar') : t('puxar'),
                    quando: tempoRelativo(status.lastSyncAt),
                  })
                : t('Ainda não sincronizado com outro computador.')}
            </p>
          </div>

          <div className="space-y-2 rounded-md border border-border px-3 py-2">
            <p className="text-sm font-semibold text-fg">{t('Senha de sincronização deste computador')}</p>
            <p className="text-xs text-fg-muted">
              {status.hasPassword
                ? t('Outros computadores precisam digitar esta senha para puxar ou enviar dados para cá.')
                : t('Sem senha definida, este computador não pode fornecer nem receber sincronização. Defina uma senha para liberar.')}
            </p>
            <div className="flex flex-wrap items-end gap-2">
              <div className="w-60">
                <Field label={status.hasPassword ? t('Nova senha') : t('Definir senha')}>
                  <Input
                    type="password"
                    autoComplete="new-password"
                    placeholder={t('Mínimo 4 caracteres')}
                    value={senhaLocal}
                    onChange={(e) => setSenhaLocal(e.target.value)}
                  />
                </Field>
              </div>
              <Button onClick={definirSenha} loading={salvandoSenha} disabled={!senhaLocal.trim()}>
                {status.hasPassword ? t('Alterar senha') : t('Definir senha')}
              </Button>
              {status.hasPassword && (
                <Button variant="ghost" onClick={removerSenha}>{t('Remover senha')}</Button>
              )}
            </div>
          </div>

          <div>
            <p className="text-sm font-semibold text-fg">{t('Computadores na rede')}</p>
            {peers.length === 0 ? (
              <p className="mt-2 text-sm text-fg-muted">{t('Nenhum computador com Relay encontrado na rede ainda.')}</p>
            ) : (
              <div className="mt-2 space-y-2">
                {peers.map((peer) => {
                  const sincronizavel = Boolean(peer.hasPassword)
                  const pwd = senhas[peer.id] || ''
                  return (
                    <div key={peer.id} className="space-y-2 rounded-md border border-border px-3 py-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-fg">{peer.name}</span>
                        <span className="font-mono text-xs text-fg-subtle">{peer.ip}:{peer.syncPort}</span>
                        <Badge variant={sincronizavel ? 'success' : 'warning'}>
                          {sincronizavel ? t('Sincronizável') : t('Sem senha — não sincronizável')}
                        </Badge>
                      </div>
                      <p className="text-xs text-fg-muted">
                        {tf('Workspace: {nome}', { nome: peer.workspaceName || peer.workspaceId || '—' })}
                        {' · '}
                        {tf('Dados atualizados {quando}', { quando: tempoRelativo(peer.updatedAt) })}
                        {' · '}
                        {peer.lastSyncWithMeAt
                          ? tf('Último sync comigo {quando}', { quando: tempoRelativo(peer.lastSyncWithMeAt) })
                          : t('Nunca sincronizado comigo')}
                      </p>
                      {sincronizavel ? (
                        <div className="flex flex-wrap items-end gap-2">
                          <div className="w-56">
                            <Input
                              type="password"
                              autoComplete="off"
                              size="sm"
                              placeholder={t('Senha do computador remoto')}
                              aria-label={t('Senha do computador remoto')}
                              value={pwd}
                              onChange={(e) => setSenhas((atual) => ({ ...atual, [peer.id]: e.target.value }))}
                            />
                          </div>
                          <Button
                            size="sm"
                            onClick={() => setConfirm({ peer, acao: 'pull' })}
                            disabled={!pwd.trim() || executando}
                          >
                            {t('Puxar dados')}
                          </Button>
                          <Button
                            variant="secondary"
                            size="sm"
                            onClick={() => setConfirm({ peer, acao: 'push' })}
                            disabled={!pwd.trim() || executando}
                          >
                            {t('Enviar dados')}
                          </Button>
                        </div>
                      ) : (
                        <p className="text-xs text-warning">
                          {t('Defina uma senha no computador remoto para habilitar a sincronização.')}
                        </p>
                      )}
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(confirm)}
        onOpenChange={(v) => { if (!v && !executando) setConfirm(null) }}
        title={confirm?.acao === 'pull'
          ? tf('Puxar de {nome}', { nome: confirm?.peer?.name || '' })
          : tf('Enviar para {nome}', { nome: confirm?.peer?.name || '' })}
        description={confirm?.acao === 'pull'
          ? tf('Isto substitui os dados do workspace "{ws}" neste computador pelos dados de {nome}. Um backup automático será criado antes.', {
              ws: status?.workspace?.name || status?.workspace?.id || '—',
              nome: confirm?.peer?.name || '',
            })
          : tf('Isto substitui os dados do workspace "{ws}" em {nome} pelos dados deste computador. Um backup automático será criado lá antes.', {
              ws: status?.workspace?.name || status?.workspace?.id || '—',
              nome: confirm?.peer?.name || '',
            })}
        confirmLabel={confirm?.acao === 'pull' ? t('Puxar dados') : t('Enviar dados')}
        tone="danger"
        loading={executando}
        onConfirm={executar}
      />
    </Card>
  )
}
