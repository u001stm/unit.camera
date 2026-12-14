class Session {
  constructor(csv) {
    this.names = csv.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)
    if (!this.names.length || this.names.some(x=>/[,;"\t]|^[=+@-]/.test(x))) throw Error('Нужен один столбец фамилий без заголовка')
    this.active = null
    this.frames = new Map()
  }
  select(i) {
    if (!Number.isInteger(i) || !this.names[i]) throw Error('Нет такой строки')
    this.active = i
  }
  shutter() {
    if (this.active === null) throw Error('Выберите фамилию')
    const id = this.active
    return path => {
      if (!path || /[;\r\n"]/.test(path) || this.frames.has(path)) throw Error('Ошибка пути или повтор файла')
      this.frames.set(path,id)
    }
  }
  csv() {
    return ['path;row_id;surname', ...Array.from(this.frames,([path,i])=>[path,i+1,this.names[i]].join(';'))].join('\r\n')
  }
}
if (typeof module !== 'undefined') module.exports = Session