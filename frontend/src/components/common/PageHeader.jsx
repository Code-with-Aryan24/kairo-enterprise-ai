function PageHeader({ title, description }) {
  return (
    <div className="kairo-page-header">
      <h1 className="kairo-page-title">{title}</h1>
      {description && <p className="kairo-page-description">{description}</p>}
    </div>
  );
}

export default PageHeader;
