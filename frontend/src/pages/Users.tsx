import { EllipsisOutlined, PlusOutlined, SearchOutlined } from "@ant-design/icons";
import { Alert, App, Button, Drawer, Dropdown, Form, Input, Modal, Select, Space, Table, Tag, Tooltip } from "antd";
import type { ColumnsType } from "antd/es/table";
import dayjs from "dayjs";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  createUser,
  deleteUser,
  errorText,
  fetchRoles,
  fetchUsers,
  resetUserPassword,
  setUserLines,
  setUserRoles,
  updateUser,
  within,
  type Role,
  type UserAccount,
} from "../access";
import { fetchAlarmFilters } from "../api";
import { ListPage, StatusDot } from "../components/ListPage";
import { TemporaryPassword } from "../components/TemporaryPassword";
import { useMe, useRefreshMe } from "../me";

const PAGE_SIZE = 20;
const BEYOND = "They have permissions you do not have yourself";

type Line = { code: string; name: string };

const sameSet = (a: string[], b: string[]) => a.length === b.length && a.every((x) => b.includes(x));

function Status({ user }: { user: UserAccount }) {
  if (!user.is_active) return <StatusDot color="#8c8c8c">Disabled</StatusDot>;
  if (user.locked_until && dayjs(user.locked_until).isAfter(dayjs())) {
    return (
      <Tooltip title={`Too many failed sign-ins. Locked until ${dayjs(user.locked_until).format("HH:mm")}.`}>
        <span>
          <StatusDot color="#f5222d">Locked</StatusDot>
        </span>
      </Tooltip>
    );
  }
  if (user.must_change_password) {
    return (
      <Tooltip title="Still has a temporary password">
        <span>
          <StatusDot color="#fa8c16">Temporary password</StatusDot>
        </span>
      </Tooltip>
    );
  }
  return <StatusDot color="#52c41a">Active</StatusDot>;
}

interface UserForm {
  username: string;
  display_name: string;
  email?: string;
  password: string;
  roles: string[];
  lines: string[];
}

/** Add a user (`user` is "new") or change one. */
function UserDrawer({
  user,
  roles,
  lines,
  onClose,
  onSaved,
}: {
  user: UserAccount | "new" | null;
  roles: Role[];
  lines: Line[];
  onClose: () => void;
  /** The list has changed; `done` when everything was saved. */
  onSaved: (done: boolean) => void;
}) {
  const me = useMe();
  const [form] = Form.useForm<UserForm>();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const isNew = user === "new";
  const existing = isNew ? null : user;
  const isSelf = existing?.id === me.user.id;

  useEffect(() => {
    setError(null);
    if (!user) return;
    form.resetFields();
    if (user !== "new") {
      form.setFieldsValue({
        username: user.username,
        display_name: user.display_name,
        email: user.email ?? "",
        roles: user.roles.map((r) => r.code),
        lines: user.lines,
      });
    }
  }, [user, form]);

  const save = async (v: UserForm) => {
    setSaving(true);
    setError(null);
    const email = v.email?.trim() ?? "";
    let changed = false;
    try {
      if (!existing) {
        await createUser({
          username: v.username.trim(),
          display_name: v.display_name.trim(),
          email: email || null,
          password: v.password,
          roles: v.roles ?? [],
          lines: v.lines ?? [],
        });
      } else {
        if (v.display_name.trim() !== existing.display_name || email !== (existing.email ?? "")) {
          await updateUser(existing.id, { display_name: v.display_name.trim(), email });
          changed = true;
        }
        if (!sameSet(v.lines, existing.lines)) {
          await setUserLines(existing.id, v.lines);
          changed = true;
        }
        if (!sameSet(v.roles, existing.roles.map((r) => r.code))) {
          await setUserRoles(existing.id, v.roles);
        }
      }
      onSaved(true);
    } catch (err) {
      setError(errorText(err));
      // The earlier parts are saved: show them in the list behind the form.
      if (changed) onSaved(false);
    } finally {
      setSaving(false);
    }
  };

  // Lines come from the alarm filters, which not everyone who manages users may read.
  const lineOptions = lines.length
    ? lines.map((l) => ({ value: l.code, label: l.name }))
    : (existing?.lines ?? []).map((code) => ({ value: code, label: code.toUpperCase() }));

  return (
    <Drawer
      title={isNew ? "Add user" : "Edit user"}
      open={user !== null}
      onClose={onClose}
      width={460}
      footer={
        <Space style={{ display: "flex", justifyContent: "flex-end" }}>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="primary" loading={saving} onClick={form.submit}>
            {isNew ? "Add user" : "Save"}
          </Button>
        </Space>
      }
    >
      {error && <Alert type="error" message={error} showIcon style={{ marginBottom: 16 }} />}
      <Form<UserForm>
        form={form}
        layout="vertical"
        requiredMark="optional"
        initialValues={{ roles: [], lines: [] }}
        onFinish={save}
      >
        <Form.Item
          name="display_name"
          label="Name"
          rules={[{ required: true, whitespace: true, message: "Enter their name" }, { max: 128 }]}
        >
          <Input autoComplete="off" />
        </Form.Item>
        <Form.Item
          name="username"
          label="Username"
          required
          extra={isNew ? "They sign in with this. It cannot be changed later." : undefined}
          rules={
            isNew
              ? [
                  { required: true, message: "Enter a username" },
                  {
                    pattern: /^\s*[A-Za-z0-9._-]{3,64}\s*$/,
                    message: "3 to 64 letters, digits, dots, dashes or underscores",
                  },
                ]
              : undefined
          }
        >
          <Input disabled={!isNew} autoComplete="off" autoCapitalize="none" spellCheck={false} />
        </Form.Item>
        <Form.Item name="email" label="Email" rules={[{ type: "email", message: "Enter a valid email address" }]}>
          <Input autoComplete="off" />
        </Form.Item>
        {isNew && <TemporaryPassword />}
        <Form.Item
          name="roles"
          label="Roles"
          required
          extra={isSelf ? "You cannot change your own roles." : "What they can see and do."}
          rules={isNew ? [{ required: true, message: "Choose at least one role" }] : undefined}
        >
          <Select
            mode="multiple"
            disabled={isSelf}
            optionFilterProp="label"
            options={roles.map((r) => ({
              value: r.code,
              label: r.name,
              title: r.description,
              disabled: !within(r.permissions, me.permissions),
            }))}
          />
        </Form.Item>
        <Form.Item name="lines" label="Lines" extra="Their Alarm Queue starts with these. Leave empty for all lines.">
          <Select mode="multiple" optionFilterProp="label" options={lineOptions} />
        </Form.Item>
      </Form>
    </Drawer>
  );
}

function ResetPasswordModal({
  user,
  onClose,
  onDone,
}: {
  user: UserAccount | null;
  onClose: () => void;
  onDone: () => void;
}) {
  const [form] = Form.useForm<{ password: string }>();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => setError(null), [user]);

  const save = async ({ password }: { password: string }) => {
    if (!user) return;
    setSaving(true);
    setError(null);
    try {
      await resetUserPassword(user.id, password);
      onDone();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      title={`Reset password for ${user?.display_name ?? ""}`}
      open={user !== null}
      onCancel={onClose}
      onOk={form.submit}
      okText="Reset password"
      confirmLoading={saving}
      width={440}
      destroyOnClose
    >
      <p>This signs them out everywhere and unlocks the account if it is locked.</p>
      {error && <Alert type="error" message={error} showIcon style={{ marginBottom: 16 }} />}
      <Form form={form} layout="vertical" preserve={false} onFinish={save}>
        <TemporaryPassword />
      </Form>
    </Modal>
  );
}

export function UsersPage() {
  const me = useMe();
  const refreshMe = useRefreshMe();
  const { message, modal } = App.useApp();
  const [users, setUsers] = useState<UserAccount[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  const [role, setRole] = useState<string>();
  const [active, setActive] = useState<boolean>();
  const [roles, setRoles] = useState<Role[]>([]);
  const [lines, setLines] = useState<Line[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<UserAccount | "new" | null>(null);
  const [resetting, setResetting] = useState<UserAccount | null>(null);
  const latest = useRef(0);

  // Search once typing pauses.
  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(typed.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [typed]);

  const load = useCallback(async () => {
    const request = ++latest.current;
    setLoading(true);
    try {
      const [result, allRoles] = await Promise.all([
        fetchUsers({ search, role, active, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE }),
        fetchRoles(),
      ]);
      if (request !== latest.current) return; // a newer search has started
      setUsers(result.items);
      setTotal(result.total);
      setRoles(allRoles);
      setError(null);
      // The last user on the last page was deleted.
      if (!result.items.length && page > 1) setPage(page - 1);
    } catch (err) {
      if (request === latest.current) setError(errorText(err));
    } finally {
      if (request === latest.current) setLoading(false);
    }
  }, [search, role, active, page]);

  useEffect(() => void load(), [load]);
  useEffect(() => {
    fetchAlarmFilters().then(
      (f) => setLines(f.lines),
      () => undefined,
    );
  }, []);

  /** Runs a change, says how it went, and shows the result. */
  const act = async (change: () => Promise<unknown>, done: string) => {
    try {
      await change();
      message.success(done);
    } catch (err) {
      message.error(errorText(err));
    }
    await load();
  };

  const setEnabled = (user: UserAccount, enabled: boolean) => {
    const change = () =>
      act(
        () => updateUser(user.id, { is_active: enabled }),
        `${user.display_name} ${enabled ? "can sign in again" : "is disabled"}`,
      );
    if (enabled) return void change();
    modal.confirm({
      title: `Disable ${user.display_name}?`,
      content: "They are signed out now and cannot sign in until you enable the account again.",
      okText: "Disable",
      onOk: change,
    });
  };

  const remove = (user: UserAccount) =>
    modal.confirm({
      title: `Delete ${user.display_name}?`,
      content: `This cannot be undone, and the username ${user.username} cannot be used again. Their past work stays. To stop them signing in for a while, disable the account instead.`,
      okText: "Delete",
      okButtonProps: { danger: true },
      onOk: () => act(() => deleteUser(user.id), `${user.display_name} was deleted`),
    });

  const permissionsOf = (user: UserAccount) =>
    user.roles.flatMap((r) => roles.find((x) => x.code === r.code)?.permissions ?? []);
  const lineName = (code: string) => lines.find((l) => l.code === code)?.name ?? code.toUpperCase();

  const columns: ColumnsType<UserAccount> = [
    {
      title: "Name",
      key: "name",
      render: (_, u) => (
        <div>
          <div style={{ fontWeight: 500 }}>
            {u.display_name}
            {u.id === me.user.id && <span className="aq-muted"> (you)</span>}
          </div>
          <div className="aq-sub">{u.username}</div>
        </div>
      ),
    },
    {
      title: "Email",
      dataIndex: "email",
      render: (email: string | null) => email ?? <span className="aq-muted">—</span>,
    },
    {
      title: "Roles",
      key: "roles",
      render: (_, u) =>
        u.roles.length ? (
          <Space size={[4, 4]} wrap>
            {u.roles.map((r) => (
              <Tag key={r.code} bordered={false} style={{ margin: 0 }}>
                {r.name}
              </Tag>
            ))}
          </Space>
        ) : (
          <span className="aq-muted">No role</span>
        ),
    },
    {
      title: "Lines",
      key: "lines",
      width: 180,
      render: (_, u) =>
        u.lines.length ? u.lines.map(lineName).join(", ") : <span className="aq-muted">All lines</span>,
    },
    { title: "Status", key: "status", width: 170, render: (_, u) => <Status user={u} /> },
    {
      title: "Last sign-in",
      dataIndex: "last_login_at",
      width: 150,
      render: (at: string | null) =>
        at ? (
          <span className="aq-num">{dayjs(at).format("D MMM YYYY, HH:mm")}</span>
        ) : (
          <span className="aq-muted">Never</span>
        ),
    },
    {
      key: "actions",
      width: 56,
      align: "right",
      render: (_, u) => {
        const isSelf = u.id === me.user.id;
        if (!within(permissionsOf(u), me.permissions)) {
          return (
            <Tooltip title={BEYOND} placement="left">
              <span>
                <Button type="text" disabled icon={<EllipsisOutlined />} aria-label={`Actions for ${u.display_name}`} />
              </span>
            </Tooltip>
          );
        }
        return (
          <Dropdown
            trigger={["click"]}
            placement="bottomRight"
            menu={{
              items: [
                { key: "edit", label: "Edit", onClick: () => setEditing(u) },
                // Your own account: the password is under My account; the rest needs a colleague.
                ...(isSelf
                  ? []
                  : [
                      { key: "reset", label: "Reset password", onClick: () => setResetting(u) },
                      u.is_active
                        ? { key: "disable", label: "Disable", onClick: () => setEnabled(u, false) }
                        : { key: "enable", label: "Enable", onClick: () => setEnabled(u, true) },
                      { type: "divider" as const },
                      { key: "delete", label: "Delete", danger: true, onClick: () => remove(u) },
                    ]),
              ],
            }}
          >
            <Button type="text" icon={<EllipsisOutlined />} aria-label={`Actions for ${u.display_name}`} />
          </Dropdown>
        );
      },
    },
  ];

  const filtered = Boolean(search || role || active !== undefined);

  return (
    <>
      <ListPage
        title="Users"
        section="Admin"
        lede="Everyone who can sign in to OACS, what they can do and which lines they cover."
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setEditing("new")}>
            Add user
          </Button>
        }
        error={error}
        onRetry={() => void load()}
        filters={
          <>
            <Input
              allowClear
              prefix={<SearchOutlined />}
              placeholder="Search name, username or email"
              aria-label="Search users"
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              style={{ width: 280 }}
            />
            <Select
              allowClear
              placeholder="Any role"
              aria-label="Role"
              value={role}
              onChange={(v) => {
                setRole(v);
                setPage(1);
              }}
              options={roles.map((r) => ({ value: r.code, label: r.name }))}
              style={{ width: 200 }}
            />
            <Select
              allowClear
              placeholder="Any status"
              aria-label="Status"
              value={active}
              onChange={(v) => {
                setActive(v);
                setPage(1);
              }}
              options={[
                { value: true, label: "Enabled" },
                { value: false, label: "Disabled" },
              ]}
              style={{ width: 150 }}
            />
          </>
        }
      >
        <Table<UserAccount>
          rowKey="id"
          columns={columns}
          dataSource={users}
          loading={loading}
          scroll={{ x: 1000 }}
          locale={{ emptyText: loading || error ? " " : filtered ? "No users match" : "No users yet" }}
          pagination={{
            current: page,
            pageSize: PAGE_SIZE,
            total,
            onChange: setPage,
            showSizeChanger: false,
            hideOnSinglePage: true,
            style: { paddingInline: 16 },
          }}
        />
      </ListPage>
      <UserDrawer
        user={editing}
        roles={roles}
        lines={lines}
        onClose={() => setEditing(null)}
        onSaved={(done) => {
          if (editing !== "new" && editing?.id === me.user.id) refreshMe();
          if (done) {
            message.success(editing === "new" ? "User added" : "Changes saved");
            setEditing(null);
          }
          void load();
        }}
      />
      <ResetPasswordModal
        user={resetting}
        onClose={() => setResetting(null)}
        onDone={() => {
          message.success("Password reset");
          setResetting(null);
          void load();
        }}
      />
    </>
  );
}
