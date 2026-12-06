"""Opt-in connection diagnostics in the existing Douyin settings page."""

import streamlit as st

from creatorlab.douyin_official import CliError, DouyinOfficialProvider, MAX_WORK_PAGE_SIZE, SUPPORTED_VERSION
from creatorlab.douyin_official_import import parse_page, stage_page


def connection_panel(db, account_id):
    with st.expander("抖音官方 CLI 导入作品"):
        st.write(f"直接读取已授权账号的自有作品，每页最多 {MAX_WORK_PAGE_SIZE} 条。请在下方核对归属后入库。")
        st.caption("这一入口无需打开抖音网页。确认后缓存官方原封面；之前导入且缺封面的作品可重新读取并确认补齐。播放量和完播率等缺失字段留空。")
        if account_id is None:
            st.info("先添加并选择你的抖音账号。")
        else:
            import_page(db, account_id)

    with st.expander("抖音官方 CLI 连接检测"):
        st.write("在运行工作台的 Windows 电脑上独立安装官方 CLI。点击检测可查看本机版本和授权状态。")
        st.link_button(
            "打开抖音官方安装指南",
            "https://lf-aihub.douyinpic.com/obj/developer/douyin-open-cli/douyin-open-cli-installation-guide.md",
        )
        if not st.button("检测官方 CLI", key="douyin_official_check"):
            return
        try:
            status = DouyinOfficialProvider().connection_status()
        except CliError as exc:
            if exc.code == "CLI_NOT_FOUND":
                st.info("未找到官方 CLI。请先按官方指南安装，安装后重新检测。")
            else:
                st.warning("读取官方 CLI 状态失败。请在运行工作台的电脑上检查 CLI 能否正常运行。")
            return
        st.caption(f"本机 CLI 版本 {status.version}")
        if status.state == "signed_in":
            st.success("官方 CLI 已记录有效登录。可访问的数据范围以抖音接口实际返回为准。")
        elif status.state == "unsupported_version":
            st.info(f"当前 CLab 已核对 CLI {SUPPORTED_VERSION} 的状态协议。此安装版本尚未完成兼容性核对。")
        else:
            messages = {
                "login_required": "本机 CLI 尚未登录。请按官方指南在本机终端扫码。",
                "token_expired": "本机 CLI 的访问凭据已过期。请在本机终端查看官方 CLI 状态，按提示重新授权。",
                "review_permissions": "本机 CLI 已登录，部分默认权限需要核对。仅在所需权限不足时重新扫码。",
                "unknown": "当前无法确认授权状态。请在本机终端运行官方 CLI 的 auth status 查看。",
            }
            st.info(messages[status.state])


def import_page(db, aid):
    key = f"capture_official_cursor:{db}:{aid}"
    cursor, previous_owner = st.session_state.get(key, (None, None))
    with st.container(horizontal=True):
        latest = st.button("读取最新作品", key="capture_official_latest", type="primary")
        older = st.button("读取更早一页", key="capture_official_older", disabled=cursor is None)
    if not (latest or older):
        return
    with st.spinner("正在读取抖音官方作品…"):
        try:
            provider = DouyinOfficialProvider()
            owner = provider.work_owner()
            if older and owner != previous_owner:
                st.session_state.pop(key, None)
                st.warning("CLI 登录账号已变化，请重新读取最新作品。")
                return
            before = cursor if older else None
            response = provider.list_own_works(count=MAX_WORK_PAGE_SIZE, cursor_ms=before)
            rows, following = parse_page(response, owner, before)
            stage_page(db, aid, rows)
        except CliError as exc:
            messages = {
                "CLI_NOT_FOUND": "未找到官方 CLI。请先使用下方连接检测。",
                "AUTH_REQUIRED": "请在本机终端扫码登录，再读取作品。",
                "UNSUPPORTED_VERSION": "该 CLI 版本尚未完成兼容核对。请用下方连接检测确认版本。",
                "OWNER_MISMATCH": "作品的作者标识与本机 CLI 登录账号不一致，请重新核对授权。",
                "INVALID_CURSOR": "官方分页状态异常，已停止读取。可重新读取最新作品。",
            }
            st.warning(messages.get(exc.code, "官方 CLI 暂时未能读取作品。请检查连接，稍后重试。"))
            return
        except (ValueError, RuntimeError) as exc:
            st.warning(str(exc))
            return
    st.session_state[key] = following, owner
    from creatorlab.feedback import notify
    count_message = f"本页返回 {len(rows)} 条官方作品，请在下方核对归属。" if rows else "本页没有返回可导入作品。"
    if following is not None:
        count_message += "抖音还有更早一页，可继续读取。"
    notify(count_message, level="info")
    st.rerun()
