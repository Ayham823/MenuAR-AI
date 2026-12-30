import type { ThemeId } from "../contracts/types";
import { t } from "../i18n";

export const THEMES: ThemeId[] = ["aubergine", "basil", "ember", "ink", "saffron"];
export function ThemePicker({ value, onChange }: { value: ThemeId; onChange(theme: ThemeId): void }) {
  return <fieldset className="themes"><legend className="label" style={{ marginBottom: 8 }}>{t("brand.theme")}</legend>{THEMES.map((theme) => <label key={theme} data-theme={theme} className="theme"><input type="radio" name="theme" checked={value === theme} onChange={() => onChange(theme)} /><i /><span>{t(`theme.${theme}`)}</span></label>)}</fieldset>;
}
export const Monogram = ({ text, size = 44 }: { text: string; size?: number }) => <span className="monogram" aria-hidden style={{ width: size, height: size, fontSize: size * 0.4 }}>{text || "·"}</span>;
