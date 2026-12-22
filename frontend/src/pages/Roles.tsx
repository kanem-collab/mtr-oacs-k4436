import { CopyOutlined, DeleteOutlined, EditOutlined, EyeOutlined, PlusOutlined } from "@ant-design/icons";
import { Alert, App, Button, Drawer, Form, Input, Space, Table, Tag, Tooltip } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useState } from "react";
import {
  createRole,
  deleteRole,
  errorText,
  fetchPermissions,
  fetchRoles,
  updateRole,
  within,
  type Permission,
  type Role,
} from "../access";
import { ListPage } from "../components/ListPage";
import { PermissionGrid } from "../components/PermissionGrid";
import { useMe, useRefreshMe } from "../me";

type RoleForm = Pick<Role, "name" | "description" | "permissions">;

/** What the drawer is open for; `from` is the role to copy or change. */
type Open = { mode: "new" | "edit" | "view"; from: Role | null };

/** The code the API knows a new role by, from its name. Names in Chinese leave nothing to use. */
function codeFor(name: string): string {
  const code = name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^[^a-z]+/, "")
    .slice(0, 32)
    .replace(/_+$/, "");
  return code.length >= 2 ? code : `role_${Date.now().toString(36)}`;
}

function RoleDrawer({
  open,
  permissions,
  onClose,
  onSaved,
}: {
  open: Open | null;
  permissions: Permission[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const me = useMe();
  const [form] = Form.useForm<RoleForm>();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const readOnly = open?.mode === "view";
  const users = open?.mode === "edit" ? (open.from?.user_count ?? 0) : 0;

  useEffect(() => {
    setError(null);
    if (!open) return;
    const { mode, from } = open;
    form.setFieldsValue({
      name: from ? (mode === "new" ? `${from.name} (copy)`.slice(0, 64) : from.name) : "",
      description: from?.description ?? "",
      // A copy leaves out what this administrator cannot give.
      permissions: (from?.permissions ?? []).filter((p) => mode !== "new" || me.permissions.includes(p)),
    });
  }, [open, form, me.permissions]);

  const save = async (values: RoleForm) => {
    if (!open) return;
    setSaving(true);
    setError(null);
    const role = { ...values, name: values.name.trim(), description: values.description?.trim() ?? "" };
    try {
      if (open.mode === "edit" && open.from) await updateRole(open.from.code, role);
      else await createRole({ ...role, code: codeFor(role.name) });
      onSaved();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  };

  const title = { new: open?.from ? "Copy role" : "Add role", edit: "Edit role", view: "Role" };
  return (
    <Drawer
      title={open ? title[open.mode] : ""}
      open={open !== null}
      onClose={onClose}
      width={520}
      footer={
        readOnly ? null : (
          <Space style={{ display: "flex", justifyContent: "flex-end" }}>
            <Button onClick={onClose}>Cancel</Button>
            <Button type="primary" loading={saving} onClick={form.submit}>
              {open?.mode === "new" ? "Add role" : "Save"}
            </Button>
          </Space>
        )
      }
    >
      {error && <Alert type="error" message={error} showIcon style={{ marginBottom: 16 }} />}
      {users > 0 && (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message={`Changes apply straight away to the ${users === 1 ? "one user" : `${users} users`} with this role.`}
        />
      )}
      <Form<RoleForm> form={form} layout="vertical" requiredMark="optional" onFinish={save}>
        <Form.Item
          name="name"
          label="Name"
          rules={[{ required: true, whitespace: true, message: "Enter a name" }, { max: 64 }]}
        >
          <Input readOnly={readOnly} autoComplete="off" />
        </Form.Item>
        <Form.Item name="description" label="Description" rules={[{ max: 500 }]}>
          <Input.TextArea readOnly={readOnly} autoSize={{ minRows: 2, maxRows: 5 }} />
        </Form.Item>
        <Form.Item name="permissions" label="Permissions" required>
          <PermissionGrid permissions={permissions} own={me.permissions} readOnly={readOnly} />
        </Form.Item>
      </Form>
    </Drawer>
  );
}

export function RolesPage() {
  const me = useMe();
  const refreshMe = useRefreshMe();
  const { message, modal } = App.useApp();
  const [roles, setRoles] = useState<Role[]>([]);
  const [permissions, setPermissions] = useState<Permission[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<Open | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [allRoles, allPermissions] = await Promise.all([fetchRoles(), fetchPermissions()]);
      setRoles(allRoles);
      setPermissions(allPermissions);
      setError(null);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => void load(), [load]);

  const remove = (role: Role) =>
    modal.confirm({
      title: `Delete the role ${role.name}?`,
      content: "Nobody holds it. This cannot be undone.",
      okText: "Delete",
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await deleteRole(role.code);
          message.success(`${role.name} was deleted`);
        } catch (err) {
          message.error(errorText(err));
        }
        await load();
      },
    });

  const columns: ColumnsType<Role> = [
    {
      title: "Role",
      key: "role",
      render: (_, r) => (
        <div>
          <Space size={8}>
            <span style={{ fontWeight: 500 }}>{r.name}</span>
            {r.is_default && (
              <Tag bordered={false} style={{ margin: 0 }}>
                Default
              </Tag>
            )}
          </Space>
          <div className="aq-sub">{r.description}</div>
        </div>
      ),
    },
    {
      title: "Permissions",
      key: "permissions",
      width: 150,
      render: (_, r) => (
        <span className="aq-num">
          {r.permissions.length} of {permissions.length}
        </span>
      ),
    },
    { title: "Users", dataIndex: "user_count", width: 100, className: "aq-num" },
    {
      key: "actions",
      width: 150,
      align: "right",
      render: (_, r) => {
        const editable = !r.is_protected && within(r.permissions, me.permissions);
        const noDelete = r.is_default
          ? "Default roles cannot be deleted"
          : r.user_count
            ? "Users still have this role"
            : !editable
              ? "It has permissions you do not have yourself"
              : null;
        return (
          <Space size={0}>
            <Tooltip title={editable ? "Edit" : "View"}>
              <Button
                type="text"
                aria-label={`${editable ? "Edit" : "View"} ${r.name}`}
                icon={editable ? <EditOutlined /> : <EyeOutlined />}
                onClick={() => setOpen({ mode: editable ? "edit" : "view", from: r })}
              />
            </Tooltip>
            <Tooltip title="Copy">
              <Button
                type="text"
                aria-label={`Copy ${r.name}`}
                icon={<CopyOutlined />}
                onClick={() => setOpen({ mode: "new", from: r })}
              />
            </Tooltip>
            <Tooltip title={noDelete ?? "Delete"}>
              <span>
                <Button
                  type="text"
                  aria-label={`Delete ${r.name}`}
                  disabled={noDelete !== null}
                  icon={<DeleteOutlined />}
                  onClick={() => remove(r)}
                />
              </span>
            </Tooltip>
          </Space>
        );
      },
    },
  ];

  return (
    <>
      <ListPage
        title="Roles"
        section="Admin"
        lede="A role is a set of permissions. Users get everything their roles allow."
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setOpen({ mode: "new", from: null })}>
            Add role
          </Button>
        }
        error={error}
        onRetry={() => void load()}
      >
        <Table<Role>
          rowKey="code"
          columns={columns}
          dataSource={roles}
          loading={loading}
          scroll={{ x: 700 }}
          pagination={false}
          locale={{ emptyText: loading || error ? " " : "No roles yet" }}
        />
      </ListPage>
      <RoleDrawer
        open={open}
        permissions={permissions}
        onClose={() => setOpen(null)}
        onSaved={() => {
          message.success(open?.mode === "edit" ? "Changes saved" : "Role added");
          // It may be one of our own roles.
          if (open?.mode === "edit") refreshMe();
          setOpen(null);
          void load();
        }}
      />
    </>
  );
}
