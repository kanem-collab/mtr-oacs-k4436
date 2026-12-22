import { LeftOutlined, RightOutlined } from "@ant-design/icons";
import { Button, InputNumber, Select, Space, Tooltip, theme } from "antd";
import { useEffect, useState } from "react";
import "./tablePager.css";

const PAGE_SIZES = [10, 20, 50, 100];

interface Props {
  /** The page shown, from 1. */
  page: number;
  pageSize: number;
  /** Rows on every page. */
  total: number;
  /** Rows on the page shown. */
  rowCount: number;
  /** What the rows are, in the plural: "alarms". */
  noun: string;
  loading?: boolean;
  /** Whether a next page exists, when the data source knows better than the total does. */
  hasNext?: boolean;
  onPrevious: () => void;
  onNext: () => void;
  onPageSizeChange: (size: number) => void;
  /** Set when any page can be opened directly: the page number then becomes a field. */
  onJump?: (page: number) => void;
}

/** The footer of a table: the rows shown, rows per page, and the way to other pages. */
export function TablePager({
  page,
  pageSize,
  total,
  rowCount,
  noun,
  loading = false,
  hasNext,
  onPrevious,
  onNext,
  onPageSizeChange,
  onJump,
}: Props) {
  const { token } = theme.useToken();
  // Never fewer than the page shown, should rows go while someone pages through them.
  const pageCount = Math.max(page, Math.ceil(total / pageSize));
  const first = (page - 1) * pageSize + 1;
  const strong = { color: token.colorText, fontWeight: 500 };

  const [typed, setTyped] = useState<number | null>(page);
  useEffect(() => setTyped(page), [page]);
  const jump = () => {
    const wanted = typed === null ? page : Math.min(pageCount, Math.max(1, Math.round(typed)));
    setTyped(wanted);
    if (wanted !== page) onJump?.(wanted);
  };

  return (
    <div className="table-pager" style={{ borderColor: token.colorSplit, color: token.colorTextTertiary }}>
      <span>
        {rowCount > 0 && (
          <>
            <span style={strong}>
              {first.toLocaleString()}–{(first + rowCount - 1).toLocaleString()}
            </span>{" "}
            of {total.toLocaleString()} {noun}
          </>
        )}
      </span>
      <Space size={6}>
        <Select
          size="small"
          variant="borderless"
          aria-label="Rows per page"
          value={pageSize}
          options={PAGE_SIZES.map((n) => ({ value: n, label: `${n} rows` }))}
          onChange={onPageSizeChange}
          popupMatchSelectWidth={false}
        />
        <Tooltip title="Previous page">
          <Button
            size="small"
            icon={<LeftOutlined />}
            aria-label="Previous page"
            disabled={page <= 1 || loading}
            onClick={onPrevious}
          />
        </Tooltip>
        <span className="table-pager-page">
          Page{" "}
          {onJump && pageCount > 1 ? (
            <InputNumber
              className="table-pager-jump"
              size="small"
              controls={false}
              keyboard={false}
              aria-label={`Page number, of ${pageCount}`}
              style={{ width: 24 + 8 * String(pageCount).length }}
              value={typed}
              disabled={loading}
              onChange={setTyped}
              onFocus={(e) => e.target.select()}
              onPressEnter={jump}
              onBlur={jump}
            />
          ) : (
            <span style={strong}>{page.toLocaleString()}</span>
          )}{" "}
          of {pageCount.toLocaleString()}
        </span>
        <Tooltip title="Next page">
          <Button
            size="small"
            icon={<RightOutlined />}
            aria-label="Next page"
            disabled={!(hasNext ?? page < pageCount) || loading}
            onClick={onNext}
          />
        </Tooltip>
      </Space>
    </div>
  );
}
