# encoding: UTF-8
# Export every scene as a clean line-art PNG plus manifest.json into the Render AI inbox.
require 'json'
require 'fileutils'

module RenderAiExport
  FORMAT = 'renderai-sketchup'
  VERSION = 1
  LONG_SIDE = 2048

  # Temporary "line art" style: hidden line, black edges on white, no textures / sky / ground / fog / shadows.
  STYLE = {
    'RenderMode' => 1, 'Texture' => false, 'DrawHorizon' => false, 'DrawGround' => false,
    'DrawUnderground' => false, 'DisplayFog' => false, 'DisplayWatermarks' => false,
    'DrawDepthQue' => false, 'ExtendLines' => false, 'JitterEdges' => false,
    'DisplayColorByLayer' => false
  }.freeze

  def self.utf8(text)
    text.to_s.dup.force_encoding('UTF-8')
  end

  # Older Ruby on Windows returns ENV values in the system codepage.
  def self.env(name)
    value = ENV[name]
    return nil if value.nil? || value.empty?

    value.encode('UTF-8')
  rescue EncodingError
    utf8(value)
  end

  # Same folder rule as the desktop app (render_ai/desktop/settings.py: app_dir).
  def self.inbox_dir
    home = env('RENDER_AI_HOME')
    return File.join(home.tr('\\', '/'), 'inbox') if home

    base = env('APPDATA') || env('XDG_CONFIG_HOME') || File.join(utf8(Dir.home), '.config')
    File.join(base.tr('\\', '/'), 'RenderAI', 'inbox')
  end

  def self.safe_name(text)
    name = text.gsub(/[\\\/:*?"<>|\x00-\x1f]/, '_').strip
    name.empty? ? 'model' : name[0, 60]
  end

  def self.image_size(view, camera)
    aspect = camera.aspect_ratio.to_f
    aspect = view.vpwidth.to_f / view.vpheight if aspect <= 0
    return [LONG_SIDE, (LONG_SIDE / aspect).round] if aspect >= 1

    [(LONG_SIDE * aspect).round, LONG_SIDE]
  end

  def self.camera_info(camera)
    info = {
      'eye' => camera.eye.to_a.map(&:to_f), 'target' => camera.target.to_a.map(&:to_f),
      'up' => camera.up.to_a.map(&:to_f),
      'perspective' => camera.perspective?,
      'two_point' => camera.respond_to?(:is_2d?) ? camera.is_2d? : false
    }
    info['fov'] = camera.fov if camera.perspective?
    info['height'] = camera.height.to_f unless camera.perspective?
    info
  end

  # Applied after every scene switch, because a scene may bring back its own style and shadows.
  def self.apply_style(model)
    options = model.rendering_options
    STYLE.each { |key, value| options[key] = value }
    options['BackgroundColor'] = Sketchup::Color.new(255, 255, 255)
    options['ForegroundColor'] = Sketchup::Color.new(0, 0, 0)
    options['EdgeColorMode'] = 1
    model.shadow_info['DisplayShadows'] = false
  end

  def self.snapshot(model)
    view = model.active_view
    camera = view.camera
    copy = Sketchup::Camera.new(camera.eye, camera.target, camera.up)
    copy.perspective = camera.perspective?
    copy.perspective? ? copy.fov = camera.fov : copy.height = camera.height
    copy.aspect_ratio = camera.aspect_ratio
    options = model.rendering_options
    keys = STYLE.keys + %w[BackgroundColor ForegroundColor EdgeColorMode]
    {
      page: model.pages.selected_page, camera: copy,
      two_point: camera.respond_to?(:is_2d?) && camera.is_2d?,
      style: keys.map { |k| [k, options[k]] }, shadows: model.shadow_info['DisplayShadows'],
      layers: model.layers.map { |layer| [layer, layer.visible?] }
    }
  end

  def self.restore(model, state)
    model.pages.selected_page = state[:page] if state[:page]
    state[:layers].each { |layer, visible| layer.visible = visible }
    state[:style].each { |key, value| model.rendering_options[key] = value unless value.nil? }
    model.shadow_info['DisplayShadows'] = state[:shadows]
    # A copied camera cannot carry two-point perspective; the restored scene's own camera can.
    model.active_view.camera = state[:camera] unless state[:two_point] && state[:page]
  end

  # Returns the folder written. Files are numbered so that accented scene names never collide.
  def self.export(model, root = inbox_dir)
    title = model.title.to_s.empty? ? 'model' : utf8(model.title)
    stamp = Time.now.strftime('%Y%m%d-%H%M%S')
    final = File.join(root, "#{safe_name(title)}_#{stamp}")
    final += "-#{rand(1000)}" if File.exist?(final)
    work = "#{final}.tmp"
    FileUtils.mkdir_p(work)

    state = snapshot(model)
    page_options = model.options['PageOptions']
    transition = page_options['ShowTransition']
    scenes = []
    begin
      page_options['ShowTransition'] = false
      pages = model.pages.to_a
      pages = [nil] if pages.empty?
      pages.each_with_index do |page, index|
        model.pages.selected_page = page if page
        apply_style(model)
        view = model.active_view
        camera = view.camera
        width, height = image_size(view, camera)
        file = format('view_%02d.png', index + 1)
        ok = view.write_image(filename: File.join(work, file), width: width, height: height,
                              antialias: true, transparent: false)
        raise "Không ghi được ảnh #{file}" unless ok

        scenes << { 'name' => page ? utf8(page.name) : 'view', 'file' => file,
                    'width' => width, 'height' => height, 'camera' => camera_info(camera) }
      end
    rescue StandardError
      FileUtils.rm_rf(work)
      raise
    ensure
      restore(model, state)
      page_options['ShowTransition'] = transition
    end

    manifest = { 'format' => FORMAT, 'version' => VERSION, 'model' => title,
                 'exported_at' => Time.now.utc.strftime('%Y-%m-%dT%H:%M:%SZ'), 'scenes' => scenes }
    File.write(File.join(work, 'manifest.json'), JSON.pretty_generate(manifest), encoding: 'UTF-8')
    File.rename(work, final) # the app only ever sees complete exports
    final
  end

  def self.export_from_menu
    folder = export(Sketchup.active_model)
    UI.messagebox("Đã xuất sang Render AI.\nMở app > bước Camera > Nhập từ SketchUp.\n\n#{folder}")
  rescue StandardError => e
    UI.messagebox("Xuất lỗi: #{e.message}")
  end

  unless file_loaded?(__FILE__)
    UI.menu('Extensions').add_item('Xuất scene sang Render AI') { export_from_menu }
    file_loaded(__FILE__)
  end
end
