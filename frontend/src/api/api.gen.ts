// Made by scripts/make_api_types.py from gui/api.py and gui/api_types.py: do not edit.

export interface ApiError {
  error: string;
}

export interface AppInfo {
  name: string;
  version: string;
  repository: string;
  summary?: string;
  author?: string;
  license?: string;
}

export interface SurfaceInfo {
  name: string;
  category: string;
  color: string;
  looks: string[];
}

export interface Info {
  surfaces: SurfaceInfo[];
  road_looks: Record<string, Record<string, [string, string]>>;
  road_auto: Record<string, string>;
  advanced_ranges: Record<string, Record<string, [number, number, number]>>;
  gravels: string[];
  initial_file: string | null;
  app: AppInfo;
  theme: "system" | "light" | "dark";
  language: string;
  debug: boolean;
}

export interface Location {
  id: string;
  name?: string;
  country?: string;
}

export interface Mark {
  name: string;
  timing: string | null;
  surface: string | null;
  look: string | null;
  lon: number;
  lat: number;
}

export interface FileStage {
  label: string;
  stage_id: string;
  marks: unknown;
  exists: boolean;
}

export interface Drafts {
  pacenotes: string[];
  terrain: string[];
  menu: boolean;
}

export interface FileInfo {
  warnings: string[];
  notice: string | null;
  project: string | null;
  file: string;
  name: string;
  saved: boolean;
  pacenotes_unsaved: string[];
  terrain_unsaved: string[];
  menu_unsaved: boolean;
  location: Location;
  location_edited: boolean;
  description: string;
  author: Record<string, unknown>;
  licence: string;
  licences: string[];
  weather: Record<string, unknown>;
  logo: Record<string, unknown>;
  stages: FileStage[];
  opened_instead_of?: string;
  left_unsaved?: Drafts;
}

export interface SideRoad {
  name: string;
  surface: string | null;
  coords: [number, number][];
}

export interface SideZone {
  length_m: number;
  coords: [number, number][];
}

export interface SideRoads {
  source: "file" | "osm" | "edited";
  roads: SideRoad[];
  zones: SideZone[];
}

export interface Outline {
  label: string;
  stage_id: string;
  file: string;
  exists: boolean;
  line: string | null;
  length_km: number;
  trace: [number, number][];
  marks: Mark[];
  edited: boolean;
  name: string;
  place: string | null;
  color: string | null;
  in_folder: boolean;
  code: string | null;
  new: boolean;
  deleted: boolean;
  unknown: string[];
  side_roads: SideRoads | null;
}

export interface Outlines {
  stages: Outline[];
}

export interface Api {
  info(): Promise<Info | ApiError>;
  open_url(url: string): Promise<null>;
  choose_file(): Promise<string | null | ApiError>;
  choose_import(): Promise<Record<string, unknown> | null | ApiError>;
  import_route(path: string, name: string, country: string): Promise<FileInfo | ApiError>;
  open_file(path: string, ask_left?: boolean): Promise<FileInfo | ApiError>;
  new_project(name: string, country: string): Promise<FileInfo | ApiError>;
  welcome(): Promise<Record<string, unknown> | null>;
  welcome_seen(): Promise<Record<string, unknown> | ApiError>;
  check_update(): Promise<Record<string, unknown> | null>;
  set_check_updates(on: boolean): Promise<Record<string, unknown> | ApiError>;
  set_language(code: string): Promise<Record<string, unknown> | ApiError>;
  set_theme(theme: string): Promise<Record<string, unknown> | ApiError>;
  settings(): Promise<Record<string, unknown>>;
  choose_acr_dir(): Promise<Record<string, unknown> | null | ApiError>;
  set_acr_dir(folder: string | null): Promise<Record<string, unknown> | ApiError>;
  choose_builder_work(): Promise<Record<string, unknown> | null | ApiError>;
  set_builder_work(folder: string | null): Promise<Record<string, unknown> | ApiError>;
  choose_work_dir(): Promise<Record<string, unknown> | null | ApiError>;
  set_work_dir(folder: string | null, mode?: string | null): Promise<Record<string, unknown> | ApiError>;
  old_projects(): Promise<Record<string, unknown> | null>;
  move_old_projects(move: boolean): Promise<Record<string, unknown> | ApiError>;
  close_app(): Promise<null>;
  discard_unsaved(): Promise<Record<string, unknown> | ApiError>;
  outline(key: string): Promise<Outline | ApiError>;
  outlines(): Promise<Outlines | ApiError>;
  set_marks(key: string, marks: unknown[]): Promise<Record<string, unknown> | ApiError>;
  set_line(key: string, coords: unknown[]): Promise<Record<string, unknown> | ApiError>;
  set_side_roads(key: string, roads: unknown[]): Promise<Record<string, unknown> | ApiError>;
  restore_side_roads(key: string, roads: unknown[], zones: unknown[]): Promise<Record<string, unknown> | ApiError>;
  refill_side_roads(key: string): Promise<Record<string, unknown> | ApiError>;
  add_missing_side_roads(key: string): Promise<Record<string, unknown> | ApiError>;
  set_side_zones(key: string, zones: unknown[]): Promise<Record<string, unknown> | ApiError>;
  set_side_road_length(key: string, index: number, length_m: number): Promise<Record<string, unknown> | ApiError>;
  set_color(key: string, color: string): Promise<Record<string, unknown> | ApiError>;
  set_place(key: string, place: string): Promise<Record<string, unknown> | ApiError>;
  looks(): Promise<Record<string, unknown> | ApiError>;
  set_look(key: string, look: Record<string, unknown>): Promise<Record<string, unknown> | ApiError>;
  roadside_view(key: string): Promise<Record<string, unknown> | ApiError>;
  roadside_generate(key: string, kinds?: unknown[] | null): Promise<Record<string, unknown> | ApiError>;
  set_roadside_runs(key: string, runs: unknown[] | null): Promise<Record<string, unknown> | ApiError>;
  rally_view(key: string, drive?: string | null): Promise<Record<string, unknown> | ApiError>;
  set_rally(key: string, change: Record<string, unknown>, drive?: string | null): Promise<Record<string, unknown> | ApiError>;
  place_rally(key: string, kinds: unknown[], change?: Record<string, unknown> | null, drive?: string | null): Promise<Record<string, unknown> | ApiError>;
  variants(key: string): Promise<Record<string, unknown> | ApiError>;
  set_variants(key: string, variants: unknown[]): Promise<Record<string, unknown> | ApiError>;
  planting(key: string): Promise<Record<string, unknown> | ApiError>;
  set_planting(key: string, trees: unknown[]): Promise<Record<string, unknown> | ApiError>;
  replay_view(key: string, drive?: string | null): Promise<Record<string, unknown> | ApiError>;
  set_replay(key: string, hand: Record<string, unknown>, drive?: string | null): Promise<Record<string, unknown> | ApiError>;
  scenery(key: string): Promise<Record<string, unknown> | ApiError>;
  set_scenery(key: string, change: Record<string, unknown>): Promise<Record<string, unknown> | ApiError>;
  native_ground(key: string): Promise<Record<string, unknown> | ApiError>;
  set_native_ground(key: string, change: Record<string, unknown>): Promise<Record<string, unknown> | ApiError>;
  delete_scenery_data(key: string): Promise<Record<string, unknown> | ApiError>;
  scenery_view(key: string): Promise<Record<string, unknown> | ApiError>;
  rename(key: string, name: string): Promise<Record<string, unknown> | ApiError>;
  draw_snap(lonlat: unknown[]): Promise<Record<string, unknown> | ApiError>;
  draw_leg(a: unknown[], b: unknown[], follow_roads?: boolean): Promise<Record<string, unknown> | ApiError>;
  draw_roads(key: string): Promise<Record<string, unknown> | ApiError>;
  draw_through(points: unknown[], moved?: number | null, follow_roads?: boolean, ways?: unknown[] | null): Promise<Record<string, unknown> | ApiError>;
  add_stage(name: string, coords: unknown[], place?: string): Promise<Record<string, unknown> | ApiError>;
  remove_stage(key: string): Promise<Record<string, unknown> | ApiError>;
  delete_stage(key: string): Promise<Record<string, unknown> | ApiError>;
  keep_stage(key: string): Promise<Record<string, unknown> | ApiError>;
  edit_location(name?: string | null, description?: string | null): Promise<Record<string, unknown> | ApiError>;
  edit_author(name?: string, email?: string, url?: string): Promise<Record<string, unknown> | ApiError>;
  set_weather(choice: string): Promise<Record<string, unknown> | ApiError>;
  set_logo_style(choice: string): Promise<Record<string, unknown> | ApiError>;
  use_own_logo(): Promise<Record<string, unknown> | ApiError>;
  set_frame_style(choice: string): Promise<Record<string, unknown> | ApiError>;
  set_logo_frame(frame: boolean, tag: boolean, zoom?: number, x?: number, y?: number, background?: string | null, rotate?: number, text?: boolean, text_colour?: string, text_y?: number): Promise<Record<string, unknown> | ApiError>;
  choose_own_logo(): Promise<Record<string, unknown> | null | ApiError>;
  save_own_logo_png(data_url: string): Promise<Record<string, unknown> | ApiError>;
  remove_own_logo(): Promise<Record<string, unknown> | ApiError>;
  save_logo_template(name: string, preview?: string | null): Promise<Record<string, unknown> | ApiError>;
  logo_templates(): Promise<Record<string, unknown>[] | ApiError>;
  apply_logo_template(tid: string): Promise<Record<string, unknown> | ApiError>;
  delete_logo_template(tid: string): Promise<Record<string, unknown>[] | ApiError>;
  own_logo_preview(): Promise<Record<string, unknown> | ApiError>;
  own_logo_layers(): Promise<Record<string, unknown> | ApiError>;
  set_plate_border(border: boolean): Promise<Record<string, unknown> | ApiError>;
  plate_previews(): Promise<Record<string, unknown> | ApiError>;
  choose_part_image(part: string): Promise<Record<string, unknown> | null | ApiError>;
  save_part_png(part: string, data_url: string): Promise<Record<string, unknown> | ApiError>;
  remove_part_image(part: string): Promise<Record<string, unknown> | ApiError>;
  set_part(part: string, frame?: boolean, tag?: boolean, zoom?: number, x?: number, y?: number, background?: string | null, rotate?: number, text?: boolean, text_colour?: string, text_y?: number, style?: string | null): Promise<Record<string, unknown> | ApiError>;
  part_layers(part: string): Promise<Record<string, unknown> | ApiError>;
  logo_previews(): Promise<Record<string, unknown> | ApiError>;
  set_licence(licence: string): Promise<Record<string, unknown> | ApiError>;
  set_edge_posts(on: boolean): Promise<Record<string, unknown> | ApiError>;
  revert(key: string): Promise<Record<string, unknown> | ApiError>;
  save(overwrite?: boolean, move?: boolean): Promise<Record<string, unknown> | ApiError>;
  export_kml(): Promise<Record<string, unknown> | null | ApiError>;
  pack_project(): Promise<Record<string, unknown> | null | ApiError>;
  preview(key: string, opts?: Record<string, unknown> | null): Promise<Record<string, unknown> | ApiError>;
  stage_text(key: string, opts?: Record<string, unknown> | null): Promise<Record<string, unknown> | ApiError>;
  build_states(opts?: Record<string, unknown> | null): Promise<Record<string, unknown> | ApiError>;
  build(keys: unknown[], opts?: Record<string, unknown> | null, force?: boolean, targets?: unknown[] | null): Promise<Record<string, unknown> | ApiError>;
  fetch(keys: unknown[], opts?: Record<string, unknown> | null, coarse?: boolean): Promise<Record<string, unknown> | ApiError>;
  fetch_states(): Promise<Record<string, unknown> | ApiError>;
  site_files(key: string): Promise<Record<string, unknown> | ApiError>;
  open_site_files(kind: string): Promise<Record<string, unknown> | ApiError>;
  search_place(text: string): Promise<Record<string, unknown> | ApiError>;
  stage_names(key: string): Promise<Record<string, unknown> | ApiError>;
  warm_satellite(): Promise<number>;
  imagery_check(keys: unknown[]): Promise<Record<string, unknown> | ApiError>;
  landuse_check(keys: unknown[]): Promise<Record<string, unknown> | ApiError>;
  build_status(): Promise<Record<string, unknown> | null>;
  build_cancel(): Promise<null>;
  install_states(): Promise<Record<string, unknown> | ApiError>;
  menu_preview(): Promise<Record<string, unknown> | ApiError>;
  menu_picture(kind: string, key?: string | null): Promise<Record<string, unknown> | ApiError>;
  choose_menu_picture(kind: string, key?: string | null): Promise<Record<string, unknown> | null | ApiError>;
  save_menu_picture_png(kind: string, key: string | null, data_url: string): Promise<Record<string, unknown> | ApiError>;
  set_menu_picture(kind: string, key: string | null, zoom: number, x: number, y: number): Promise<Record<string, unknown> | ApiError>;
  remove_menu_picture(kind: string, key?: string | null): Promise<Record<string, unknown> | ApiError>;
  discard_menu_pictures(): Promise<Record<string, unknown> | ApiError>;
  open_credits(acr: string, folder?: boolean): Promise<Record<string, unknown> | ApiError>;
  open_ir_credits(stage_id: string, variant?: string, folder?: boolean): Promise<Record<string, unknown> | ApiError>;
  video_credits(stage_id: string): Promise<Record<string, unknown> | ApiError>;
  set_road_look(key: string, kind: string, look: string): Promise<Record<string, unknown> | ApiError>;
  install_spec(key: string): Promise<Record<string, unknown> | ApiError>;
  install(keys: unknown[]): Promise<Record<string, unknown> | ApiError>;
  uninstall(keys: unknown[]): Promise<Record<string, unknown> | ApiError>;
  uninstall_lost(ids: unknown[]): Promise<Record<string, unknown> | ApiError>;
  old_named_stages(): Promise<Record<string, unknown> | null>;
  remove_old_named(): Promise<Record<string, unknown> | ApiError>;
  install_check(): Promise<Record<string, unknown> | ApiError>;
  install_fix(what: string): Promise<Record<string, unknown> | ApiError>;
  game_running(): Promise<boolean>;
  install_status(): Promise<Record<string, unknown> | null>;
  install_cancel(): Promise<null>;
  test_play_options(key: string): Promise<Record<string, unknown> | ApiError>;
  test_play_cars(): Promise<unknown[] | ApiError>;
  test_play_prefer(car: string | null): Promise<string | null | ApiError>;
  test_play(key: string, choice: Record<string, unknown>): Promise<Record<string, unknown> | ApiError>;
  built_view(key: string, opts?: Record<string, unknown> | null): Promise<Record<string, unknown> | ApiError>;
  ir_view(key: string, variant?: string | null, drive?: string | null): Promise<Record<string, unknown> | ApiError>;
  pacenote_view(key: string, variant?: string | null): Promise<Record<string, unknown> | ApiError>;
  pacenote_guess(key: string, lonlat: unknown[], variant?: string | null): Promise<Record<string, unknown> | ApiError>;
  set_pacenote_edits(key: string, edits: unknown[], versions?: Record<string, unknown> | null, crests?: boolean, memo?: string | null, variant?: string | null): Promise<Record<string, unknown> | ApiError>;
  backgrounds(): Promise<Record<string, unknown> | ApiError>;
  reach_check(lon: number, lat: number): Promise<boolean | ApiError>;
  terrain_view(key: string): Promise<Record<string, unknown> | ApiError>;
  surface_view(key: string): Promise<Record<string, unknown> | ApiError>;
  road_edges(key: string): Promise<Record<string, unknown> | ApiError>;
  set_road_edges(key: string, drawn: unknown[]): Promise<Record<string, unknown> | ApiError>;
  canopy_view(key: string): Promise<Record<string, unknown> | ApiError>;
  land_cover_view(key: string): Promise<Record<string, unknown> | ApiError>;
  pointcloud_view(key: string): Promise<Record<string, unknown> | ApiError>;
  scene3d(key: string, variant?: string | null, drive?: string | null): Promise<Record<string, unknown> | ApiError>;
  codriver_voices(): Promise<Record<string, unknown> | ApiError>;
  speak(text: string, voice?: string | null): Promise<Record<string, unknown>>;
  voices(): Promise<Record<string, unknown>>;
  fetch_voices(): Promise<Record<string, unknown> | ApiError>;
  stop_speaking(): Promise<null>;
  page_error(message: string): Promise<null>;
  log(): Promise<Record<string, unknown> | ApiError>;
}
