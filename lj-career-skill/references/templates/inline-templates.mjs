// inline-templates.mjs — 把模板壳内联为自包含设计稿(共享样式内联进 <style>)
// 用法: node inline-templates.mjs
// 效果: <link href="frame/base.css"> → <style>…内联…</style>;示例照片 src → 相对路径
// 注:不注入 toolbar/editor.js(lj 学员场景零依赖,浏览器直接打开即见版式)
import { readFileSync, writeFileSync, readdirSync } from 'node:fs'
import { join, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const SHELL_CSS = join(here, 'frame', 'base.css') // 本目录内残留 frame 时使用(来源侧)
const css = readFileSync(SHELL_CSS, 'utf8')
const stamp =
  '<!-- lj 内置简历模板(自包含设计稿);生成学员副本时替换示例内容与照片(src 留空或换成本人照片) -->\n'

for (const f of readdirSync(here).filter((f) => /^\d{2}-.*\.html$/.test(f))) {
  let html = readFileSync(join(here, f), 'utf8')
  html = html.replace('<link rel="stylesheet" href="frame/base.css">',
    `<style>\n${css}</style>`)
  html = html.replace('src="../fictional-resume-photo.png"',
    'src="fictional-resume-photo.png"')
  writeFileSync(join(here, f), html.replace('<head><meta charset="utf-8">',
    '<head><meta charset="utf-8">' + stamp))
  console.log(`ok ${f}`)
}
