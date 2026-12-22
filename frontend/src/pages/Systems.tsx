import { PlusOutlined } from "@ant-design/icons";
import {
  Alert,
  App,
  Button,
  Divider,
  Drawer,
  Form,
  Input,
  List,
  Modal,
  Select,
  Space,
  Switch,
  Table,
  Typography,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import dayjs from "dayjs";
import { useCallback, useEffect, useState } from "react";
import {
  createSystem,
  createSystemKey,
  errorText,
  fetchPermissions,
  fetchSystems,
  revokeSystemKey,
  updateSystem,
  within,
  type ConnectedSystem,
  type Permission,
  type SystemKey,
} from "../access";
import { ListPage, StatusDot } from "../components/ListPage";
import { PermissionGrid } from "../components/PermissionGrid";
import { useMe } from "../me";

/** What the backend lets a connected system do (SYSTEM_PERMISSIONS); the rest is for people. */
const SYSTEM_PERMISSIONS = [
  "alarms.view",
  "alarms.review",
  "dashboard.view",
  "data.export",
  "data.import",
  "ml.view",
  "ml.run",
  "ml.train",
];

const KEY_LIFETIMES = [
  { value: 30, label: "30 days" },
  { value: 90, label: "90 days" },
  { value: 365, label: "1 year" },
  { value: 730, label: "2 years" },
];

const isLive = (key: SystemKey) => !key.revoked_at && dayjs(key.expires_at).isAfter(dayjs());
const day = (at: string) => dayjs(at).format("D MMM YYYY");

function lastUsed(system: ConnectedSystem): string | null {
  const times = system.keys.flatMap((k) => (k.last_used_at ? [k.last_used_at] : []));
  return times.length ? times.reduce((a, b) => (dayjs(a).isAfter(b) ? a : b)) : null;
}

/** The keys of a saved system. */
function Keys({
  system,
  readOnly,
  onChanged,
}: {
  system: ConnectedSystem;
  readOnly: boolean;
  onChanged: () => Promise<void>;
}) {
  const { message, modal } = App.useApp();
  const [days, setDays] = useState(365);
  const [creating, setCreating] = useState(false);
  const [created, setCreated] = useState<string | null>(null);

  const create = async () => {
    setCreating(true);
    try {
      setCreated((await createSystemKey(system.id, days)).key);
      await onChanged();
    } catch (err) {
      message.error(errorText(err));
    } finally {
      setCreating(false);
    }
  };

  const revoke = (key: SystemKey) =>
    modal.confirm({
      title: `Revoke the key ${key.prefix}…?`,
      content: `${system.name} can no longer use it from this moment. This cannot be undone.`,
      okText: "Revoke",
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await revokeSystemKey(system.id, key.id);
          message.success("Key revoked");
        } catch (err) {
          message.error(errorText(err));
        }
        await onChanged();
      },
    });

  return (
    <>
      <Divider />
      <Typography.Title level={5} style={{ marginTop: 0 }}>
        Keys
      </Typography.Title>
      <Typography.Paragraph type="secondary">
        The system sends its key with every request. To replace one, create the new key, change the system over, then
        revoke the old key.
      </Typography.Paragraph>
      <List<SystemKey>
        size="small"
        bordered
        dataSource={[...system.keys].sort((a, b) => b.created_at.localeCompare(a.created_at))}
        locale={{ emptyText: "No keys yet. The system cannot connect without one." }}
        renderItem={(key) => (
          <List.Item
            actions={
              isLive(key) && !readOnly
                ? [
                    <Button key="revoke" size="small" danger type="text" onClick={() => revoke(key)}>
                      Revoke
                    </Button>,
                  ]
                : undefined
            }
          >
            <List.Item.Meta
              title={<Typography.Text code>{key.prefix}…</Typography.Text>}
              description={
                (key.revoked_at
                  ? `Revoked ${day(key.revoked_at)}`
                  : `${isLive(key) ? "Expires" : "Expired"} ${day(key.expires_at)}`) +
                (key.last_used_at
                  ? ` · Last used ${dayjs(key.last_used_at).format("D MMM YYYY, HH:mm")}`
                  : " · Never used")
              }
            />
          </List.Item>
        )}
      />
      {!readOnly && (
        <Space style={{ marginTop: 12 }}>
          <Select
            aria-label="How long the key lasts"
            value={days}
            onChange={setDays}
            options={KEY_LIFETIMES}
            style={{ width: 110 }}
          />
          <Button loading={creating} onClick={() => void create()}>
            Create key
          </Button>
        </Space>
      )}
      <Modal
        title="Copy the new key"
        open={created !== null}
        closable={false}
        maskClosable={false}
        keyboard={false}
        // Otherwise the key stays in the page after closing.
        destroyOnClose
        footer={
          <Button type="primary" onClick={() => setCreated(null)}>
            I have copied it
          </Button>
        }
      >
        <Alert
          type="warning"
          showIcon
          message="This is the only time the key is shown."
          description="Keep it somewhere safe, such as the other system's secret store. Anyone with it can act as this system."
          style={{ marginBottom: 16 }}
        />
        <Typography.Paragraph code copyable={{ text: created ?? "" }} style={{ wordBreak: "break-all" }}>
          {created}
        </Typography.Paragraph>
      </Modal>
    </>
  );
}

type SystemForm = Pick<ConnectedSystem, "name" | "description" | "permissions"> & { is_active: boolean };

function SystemDrawer({
  open,
  system,
  permissions,
  onClose,
  onSaved,
  onKeysChanged,
}: {
  open: boolean;
  /** null to add one. */
  system: ConnectedSystem | null;
  permissions: Permission[];
  onClose: () => void;
  onSaved: (saved: ConnectedSystem) => Promise<void>;
  onKeysChanged: () => Promise<void>;
}) {
  const me = useMe();
  const { message } = App.useApp();
  const [form] = Form.useForm<SystemForm>();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const readOnly = system !== null && !within(system.permissions, me.permissions);
  const id = system?.id;

  // Only when another system is opened: a new key must not undo what is being typed.
  useEffect(() => {
    setError(null);
    if (!open) return;
    form.setFieldsValue({
      name: system?.name ?? "",
      description: system?.description ?? "",
      permissions: system?.permissions ?? [],
      is_active: system?.is_active ?? true,
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, id, form]);

  const save = async ({ is_active, ...values }: SystemForm) => {
    setSaving(true);
    setError(null);
    const fields = { ...values, name: values.name.trim(), description: values.description?.trim() ?? "" };
    try {
      const saved = system
        ? await updateSystem(system.id, { ...fields, is_active })
        : await createSystem(fields);
      message.success(system ? "Changes saved" : "System added. Now create its key.");
      await onSaved(saved);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Drawer
      title={system ? system.name : "Add connected system"}
      open={open}
      onClose={onClose}
      width={520}
      footer={
        readOnly ? null : (
          <Space style={{ display: "flex", justifyContent: "flex-end" }}>
            <Button onClick={onClose}>{system ? "Close" : "Cancel"}</Button>
            <Button type="primary" loading={saving} onClick={form.submit}>
              {system ? "Save" : "Add system"}
            </Button>
          </Space>
        )
      }
    >
      {error && <Alert type="error" message={error} showIcon style={{ marginBottom: 16 }} />}
      {readOnly && (
        <Alert
          type="info"
          showIcon
          message="You cannot change this system: it has permissions you do not have yourself."
          style={{ marginBottom: 16 }}
        />
      )}
      <Form<SystemForm> form={form} layout="vertical" requiredMark="optional" disabled={readOnly} onFinish={save}>
        <Form.Item
          name="name"
          label="Name"
          rules={[{ required: true, whitespace: true, message: "Enter a name" }, { max: 64 }]}
        >
          <Input autoComplete="off" placeholder="e.g. OPMS" />
        </Form.Item>
        <Form.Item name="description" label="Description" rules={[{ max: 500 }]}>
          <Input.TextArea autoSize={{ minRows: 2, maxRows: 5 }} />
        </Form.Item>
        {system && (
          <Form.Item
            name="is_active"
            label="Allowed to connect"
            required
            valuePropName="checked"
            extra="When off, all its keys stop working until you turn it on again."
          >
            <Switch />
          </Form.Item>
        )}
        <Form.Item name="permissions" label="Permissions" required>
          <PermissionGrid
            permissions={permissions.filter((p) => SYSTEM_PERMISSIONS.includes(p.code))}
            own={me.permissions}
            readOnly={readOnly}
          />
        </Form.Item>
      </Form>
      {system && <Keys key={system.id} system={system} readOnly={readOnly} onChanged={onKeysChanged} />}
    </Drawer>
  );
}

export function SystemsPage() {
  const [systems, setSystems] = useState<ConnectedSystem[]>([]);
  const [permissions, setPermissions] = useState<Permission[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  /** The system in the drawer, "new" for the add form, or null when closed. */
  const [openId, setOpenId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [allSystems, allPermissions] = await Promise.all([fetchSystems(), fetchPermissions()]);
      setSystems(allSystems);
      setPermissions(allPermissions);
      setError(null);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => void load(), [load]);

  const columns: ColumnsType<ConnectedSystem> = [
    {
      title: "System",
      key: "system",
      render: (_, s) => (
        <div>
          <div style={{ fontWeight: 500 }}>{s.name}</div>
          <div className="aq-sub">{s.description}</div>
        </div>
      ),
    },
    {
      title: "Permissions",
      key: "permissions",
      width: 130,
      render: (_, s) => <span className="aq-num">{s.permissions.length}</span>,
    },
    {
      title: "Keys in use",
      key: "keys",
      width: 220,
      render: (_, s) => {
        const live = s.keys.filter(isLive);
        if (!live.length) return <span className="aq-muted">None</span>;
        const next = live.reduce((a, b) => (dayjs(a.expires_at).isBefore(b.expires_at) ? a : b));
        return (
          <div>
            <div className="aq-num">{live.length}</div>
            <div className="aq-sub">Next expires {day(next.expires_at)}</div>
          </div>
        );
      },
    },
    {
      title: "Last used",
      key: "used",
      width: 170,
      render: (_, s) => {
        const at = lastUsed(s);
        return at ? (
          <span className="aq-num">{dayjs(at).format("D MMM YYYY, HH:mm")}</span>
        ) : (
          <span className="aq-muted">Never</span>
        );
      },
    },
    {
      title: "Status",
      key: "status",
      width: 120,
      render: (_, s) =>
        s.is_active ? (
          <StatusDot color="#52c41a">On</StatusDot>
        ) : (
          <StatusDot color="#8c8c8c">Off</StatusDot>
        ),
    },
    {
      key: "actions",
      width: 100,
      align: "right",
      render: (_, s) => (
        <Button size="small" aria-label={`Manage ${s.name}`} onClick={() => setOpenId(s.id)}>
          Manage
        </Button>
      ),
    },
  ];

  return (
    <>
      <ListPage
        title="Connected Systems"
        section="Admin"
        lede="Other software that uses OACS through its API. Each has its own keys and permissions."
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setOpenId("new")}>
            Add system
          </Button>
        }
        error={error}
        onRetry={() => void load()}
      >
        <Table<ConnectedSystem>
          rowKey="id"
          columns={columns}
          dataSource={systems}
          loading={loading}
          scroll={{ x: 900 }}
          pagination={false}
          locale={{ emptyText: loading || error ? " " : "No connected systems yet" }}
        />
      </ListPage>
      <SystemDrawer
        open={openId !== null}
        system={systems.find((s) => s.id === openId) ?? null}
        permissions={permissions}
        onClose={() => setOpenId(null)}
        onSaved={async (saved) => {
          await load();
          // Stay open after adding: the system still needs its key.
          setOpenId(openId === "new" ? saved.id : null);
        }}
        onKeysChanged={load}
      />
    </>
  );
}
